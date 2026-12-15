"""Regression cases for the client code review of 2026-12-14."""

import asyncio
import datetime
from decimal import Decimal
import os
from types import SimpleNamespace
import uuid

import asynckb
from asynckb import kes
from asynckb.connection import Connection, _StatementCache
from asynckb.pool import Pool
from asynckb.transaction import Transaction, TransactionState
from asynckb.dialects.sqlalchemy import (
    KESMySQLDialect_asynckb,
    KESOracleDialect_asynckb,
    KESSQLServerDialect_asynckb,
)
import pytest
from sqlalchemy import Boolean, Column, Integer, MetaData, Numeric, Table
from sqlalchemy import inspect, select
from sqlalchemy import exc
from sqlalchemy import event
from sqlalchemy.dialects import mysql, mssql
from sqlalchemy.ext.asyncio import create_async_engine
from tests.kes.support.config import KESConfig, unique_object_name


@pytest.mark.unit
def test_oracle_compiler_retains_explicit_schema():
    table = Table('orders', MetaData(), Column('id', Integer), schema='sales')
    dialect = KESOracleDialect_asynckb()
    assert 'sales.orders' in str(select(table).compile(dialect=dialect))
    translated = dialect.identifier_preparer._with_schema_translate(
        {'sales': 'archive'})
    assert translated.schema_for_object(table) == '__[SCHEMA_sales]'


@pytest.mark.unit
@pytest.mark.parametrize('type_', [Boolean(), mssql.BIT()])
def test_sqlserver_boolean_bind_processor_preserves_bool(type_):
    dialect = KESSQLServerDialect_asynckb()
    process = type_.dialect_impl(dialect).bind_processor(dialect)
    assert process(False) is False
    assert process(True) is True
    assert process(None) is None


@pytest.mark.unit
@pytest.mark.parametrize('mode,query', [
    ('mysql', 'CALL demo($1) # ignore $9\n'),
    ('mysql', 'SELECT `$9`, $1'),
    ('oracle', "SELECT q'[it\'s $9]', $1"),
    ('sqlserver', 'SELECT [$9], $1'),
])
def test_direction_count_uses_current_mode_lexer(mode, query):
    assert kes.bind_parameter_oids(query, ['in'], mode=mode) == (0x20000000,)


@pytest.mark.unit
def test_gc_checks_cached_statement_identity():
    async def scenario():
        loop = asyncio.get_running_loop()
        cache = _StatementCache(loop=loop, max_size=2,
                                on_remove=lambda stmt: None, max_lifetime=0)

        class State:
            refs = 0
            record_class = asynckb.Record
            ignore_custom_codec = False
            closed = False
            query = 'SELECT $1'

            def __init__(self, name):
                self.name = name

            def mark_closed(self):
                self.closed = True

        old, current = State('old'), State('current')
        cache.put(('SELECT $1', asynckb.Record, False), current)
        con = SimpleNamespace(_kes_mode='mysql', _stmt_cache=cache,
                              _named_statements={'old': old},
                              _stmts_to_close=set())
        Connection._maybe_gc_stmt(con, old)
        assert old.closed
        assert old in con._stmts_to_close
        assert not current.closed

    asyncio.run(scenario())


@pytest.mark.unit
def test_pool_initialization_cancellation_terminates_established_holders():
    """取消初始化时已建立的连接必须全部终止。"""
    async def scenario():
        started = asyncio.Event()
        allow_second = asyncio.Event()
        connections = []

        class FakeConnection(Connection):
            __slots__ = ('closed', 'terminated')

            def __init__(self):
                self.closed = False
                self.terminated = False

            def is_closed(self):
                return self.closed

            def terminate(self):
                self.terminated = True
                self.closed = True

            async def close(self, timeout=None):
                self.closed = True

        calls = 0

        async def connect(**kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                started.set()
                await allow_second.wait()
            con = FakeConnection()
            connections.append(con)
            return con

        pool = Pool(min_size=2, max_size=2, max_queries=10,
                    max_inactive_connection_lifetime=0, connect=connect,
                    loop=asyncio.get_running_loop(),
                    connection_class=FakeConnection,
                    record_class=asynckb.Record)
        task = asyncio.create_task(pool._async__init__())
        await asyncio.wait_for(started.wait(), timeout=1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        allow_second.set()
        assert connections and all(con.terminated for con in connections)
        assert pool.is_closing()

    asyncio.run(scenario())


@pytest.mark.unit
def test_pool_rejects_wrong_connection_type_and_terminates_it():
    """连接回调返回错误的 asynckb Connection 类型时应终止该连接。"""
    async def scenario():
        class Expected(Connection):
            __slots__ = ('closed',)

            def __init__(self):
                self.closed = False
                self._protocol = None
                self._aborted = False

            def is_closed(self):
                return self.closed

            def terminate(self):
                self.closed = True

        class Wrong(Connection):
            __slots__ = ('terminated', 'closed')

            def __init__(self):
                self.terminated = False
                self.closed = False

            def is_closed(self):
                return self.closed

            def terminate(self):
                self.terminated = True
                self.closed = True

        wrong = Wrong()
        connect_calls = 0

        async def connect(**kwargs):
            nonlocal connect_calls
            connect_calls += 1
            return wrong if connect_calls == 1 else Expected()

        pool = Pool(min_size=0, max_size=1, max_queries=10,
                    max_inactive_connection_lifetime=0, connect=connect,
                    loop=asyncio.get_running_loop(),
                    connection_class=Expected,
                    record_class=asynckb.Record)
        with pytest.raises(
                asynckb.InterfaceError, match='expected pool connect'):
            await pool._get_new_connection()
        assert wrong.terminated
        recovered = await pool._get_new_connection()
        assert type(recovered) is Expected

    asyncio.run(scenario())


@pytest.mark.unit
def test_transaction_start_failure_clears_top_transaction():
    """BEGIN 失败不能遗留 _top_xact，后续事务仍可启动。"""
    async def scenario():
        class Protocol:
            def is_in_transaction(self):
                return False

        class FakeConnection:
            _pool_release_ctr = 0
            _kes_mode = 'sqlserver'
            _top_xact = None

            def __init__(self):
                self.calls = 0

            def is_closed(self):
                return False

            async def execute(self, query):
                self.calls += 1
                if self.calls == 1:
                    raise RuntimeError('BEGIN failed')

            def transaction(self):
                return Transaction(self, None, False, False)

            _protocol = Protocol()

        con = FakeConnection()
        first = con.transaction()
        with pytest.raises(RuntimeError, match='BEGIN failed'):
            await first.start()
        assert con._top_xact is None
        assert first._state is TransactionState.FAILED
        second = con.transaction()
        await second.start()
        assert con._top_xact is second

    asyncio.run(scenario())


@pytest.mark.unit
def test_batch_savepoint_failure_attempts_rollback_after_server_acceptance():
    async def scenario():
        class Protocol:
            queries_count = 0

            @staticmethod
            def _get_timeout(timeout):
                return timeout

        class FakeConnection:
            _kes_mode = 'sqlserver'
            _protocol = Protocol()
            _stmt_exclusive_section = None
            commands = []

            def _get_unique_id(self, prefix):
                return f'{prefix}_1'

            def is_in_transaction(self):
                return True

            def is_closed(self):
                return False

            def terminate(self):
                raise AssertionError('connection should remain usable')

            async def execute(self, query, *args, **kwargs):
                self.commands.append(query)
                self._protocol.queries_count += 1
                if query.startswith('SAVEPOINT '):
                    # The server accepted the command, then its response was
                    # interrupted before Connection marked setup complete.
                    raise RuntimeError('savepoint response interrupted')

        connection = FakeConnection()
        with pytest.raises(RuntimeError, match='response interrupted'):
            await Connection._bind_execute_many(
                connection, object(), [], timeout=1, return_rows=False)
        assert connection.commands[0].startswith('SAVEPOINT ')
        assert connection.commands[1].startswith('ROLLBACK TO ')

    asyncio.run(scenario())


@pytest.mark.unit
@pytest.mark.parametrize('expression,expected', [
    ("'A::B'::character varying", "'A::B'"),
    ("coalesce('A::B'::text, 'C::D'::text)", "coalesce('A::B', 'C::D')"),
    ('"A::B"::text', '"A::B"'),
    ("q'[A::B]'::text", "q'[A::B]'"),
    ("'A::B'::pg_catalog.varchar(12)", "'A::B'"),
])
def test_reflection_cast_removal_preserves_literals(expression, expected):
    actual = KESOracleDialect_asynckb._kes_oracle_expression(expression)
    assert actual == expected


@pytest.mark.unit
@pytest.mark.parametrize('dialect_class', [
    KESMySQLDialect_asynckb, KESOracleDialect_asynckb,
    KESSQLServerDialect_asynckb,
])
def test_numeric_processors_preserve_decimal_precision(dialect_class):
    dialect = dialect_class()
    type_ = Numeric(38, 18).dialect_impl(dialect)
    value = Decimal('12345678901234567890.123456789012345678')
    bind = type_.bind_processor(dialect)
    result = type_.result_processor(dialect, None)
    assert (bind(value) if bind else value) == value
    assert (result(value) if result else value) == value


@pytest.mark.unit
def test_mysql_time_processor_preserves_decoded_duration():
    dialect = KESMySQLDialect_asynckb()
    type_ = mysql.TIME(fsp=6).dialect_impl(dialect)
    process = type_.result_processor(dialect, None)
    assert process is None
    for value in (datetime.time(12, 34, 56, 123456), datetime.time(),
                  datetime.timedelta(hours=50, microseconds=123456),
                  datetime.timedelta(hours=-25), None):
        assert (process(value) if process else value) == value


@pytest.mark.unit
@pytest.mark.parametrize('as_uuid', [True, False])
def test_sqlserver_uuid_processor_accepts_decoded_uuid(as_uuid):
    dialect = KESSQLServerDialect_asynckb()
    type_ = mssql.UNIQUEIDENTIFIER(as_uuid=as_uuid).dialect_impl(dialect)
    process = type_.result_processor(dialect, None)
    value = uuid.UUID('12345678-1234-5678-1234-567812345678')
    assert (process(value) if process else value) == (
        value if as_uuid else str(value))


@pytest.mark.unit
@pytest.mark.parametrize('query,expected', [
    ('DEALLOCATE ALL; -- clear statements\n', True),
    ('DEALLOCATE ALL; SELECT 1', True),
    ('DEALLOCATE demo; SELECT 1 -- keep syntax valid\n', 'demo'),
    ("DEALLOCATE demo; SELECT 'inside; string'", 'demo'),
    ('/* before */ DEALLOCATE /* name */ PREPARE "a"; /* after */', 'a'),
    ('DEALLOCATE "ALL";', 'ALL'),
    ('SELECT 1; DEALLOCATE ALL', None),
    ("SELECT 'DEALLOCATE ALL'", None),
])
def test_deallocate_lexer_handles_comments_without_matching_other_sql(
        query, expected):
    assert kes.deallocated_statement(query) == expected


@pytest.fixture(params=['mysql', 'oracle', 'sqlserver'])
def review_config(request):
    if not os.environ.get('ASYNCKB_KES_PASSWORD'):
        pytest.skip('ASYNCKB_KES_PASSWORD is required')
    return KESConfig.from_env(request.param)


@pytest.mark.integration
def test_sqlalchemy_high_precision_numeric_round_trip(review_config):
    async def scenario():
        engine = create_async_engine(review_config.sqlalchemy_dsn())
        try:
            for precision, scale, literal in (
                (18, 2, '1000000000000000.01'),
                (20, 4, '12345678901234.1251'),
                (20, 18, '0.1234567890123456'),
                (38, 18, '12345678901234567890.123456789012345678'),
            ):
                table = Table(
                    unique_object_name('precision', review_config.mode),
                    MetaData(), Column('id', Integer, primary_key=True,
                                       autoincrement=False),
                    Column('amount', Numeric(precision, scale)),
                )
                value = Decimal(literal)
                negative = value.copy_negate()
                async with engine.begin() as con:
                    await con.run_sync(table.create)
                    try:
                        await con.execute(table.insert(),
                                          {'id': 1, 'amount': value})
                        assert await con.scalar(
                            select(table.c.amount)) == value
                        await con.execute(table.update().values(
                            amount=negative).where(table.c.id == 1))
                        await con.execute(table.insert(), [
                            {'id': 2, 'amount': value},
                            {'id': 3, 'amount': negative},
                        ])
                        raw = await con.get_raw_connection()
                        driver = raw.driver_connection
                        await driver.execute(
                            f'INSERT INTO {table.name} VALUES ($1, $2)',
                            4, value,
                        )
                        expected = [(1, negative), (2, value),
                                    (3, negative), (4, value)]
                        rows = (await con.execute(select(table).order_by(
                            table.c.id))).all()
                        native = await driver.fetch(
                            f'SELECT id, amount FROM {table.name} ORDER BY id')
                        assert [tuple(row) for row in rows] == expected
                        assert [tuple(row) for row in native] == expected
                        assert all(type(row.amount) is Decimal for row in rows)
                        assert all(type(row['amount']) is Decimal
                                   for row in native)
                        columns = await con.run_sync(
                            lambda sync: inspect(sync).get_columns(table.name))
                        column_type = next(c['type'] for c in columns
                                           if c['name'] == 'amount')
                        assert column_type.precision == precision
                        assert column_type.scale == scale
                    finally:
                        await con.run_sync(table.drop)
        finally:
            await engine.dispose()

    asyncio.run(scenario())


@pytest.mark.integration
@pytest.mark.parametrize('first_mode,next_mode', [
    ('mysql', 'oracle'), ('oracle', 'sqlserver'), ('sqlserver', 'mysql'),
])
def test_engine_keeps_dialect_identity_and_rejects_mode_changes(
        first_mode, next_mode):
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')
        configs = [KESConfig.from_env(mode)
                   for mode in (first_mode, next_mode)]
        connections = []

        async def creator():
            config = configs[len(connections)]
            con = await asynckb.connect(**config.connection_kwargs())
            connections.append(con)
            return con

        engine = create_async_engine('kingbase+asynckb://',
                                     async_creator=creator)
        original_type = type(engine.dialect)
        try:
            async with engine.connect() as first:
                result = await first.exec_driver_sql('SELECT 1')
                assert result.scalar_one() == 1
                assert type(engine.dialect) is original_type
                with pytest.raises(exc.InvalidRequestError,
                                   match=f'mode.*{next_mode}.*{first_mode}'):
                    async with engine.connect():
                        pytest.fail('incompatible connection entered the pool')
                assert connections[1].is_closed()
                result = await first.exec_driver_sql('SELECT 2')
                assert result.scalar_one() == 2
        finally:
            await engine.dispose()

    asyncio.run(scenario())


@pytest.mark.integration
@pytest.mark.parametrize('register_before_connect', [True, False])
def test_engine_dialect_events_survive_mode_initialization(
        register_before_connect):
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')
        engine = create_async_engine(
            KESConfig.from_env('mysql').sqlalchemy_dsn())
        seen = []

        def observe(cursor, statement, parameters, context):
            seen.append(statement)

        try:
            if register_before_connect:
                event.listen(engine.sync_engine, 'do_execute', observe)
            async with engine.connect() as con:
                await con.exec_driver_sql('SELECT 1')
            if not register_before_connect:
                event.listen(engine.sync_engine, 'do_execute', observe)
            seen.clear()
            async with engine.connect() as con:
                result = await con.exec_driver_sql('SELECT 42')
                assert result.scalar_one() == 42
            assert seen == ['SELECT 42']
        finally:
            await engine.dispose()

    asyncio.run(scenario())


@pytest.mark.integration
def test_multiset_fetch_rejects_merged_business_rows():
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')
        config = KESConfig.from_env('sqlserver')
        con = await asynckb.connect(**config.connection_kwargs())
        try:
            for query in ("SELECT 101 AS id, 'order A' AS label; "
                          "SELECT 101 AS id, 500.00 AS total",
                          'SELECT 1 AS id WHERE 1=0; SELECT 2 AS id'):
                with pytest.raises(asynckb.UnsupportedClientFeatureError,
                                   match='multiple result sets'):
                    await con.fetch(query)
                assert await con.fetchval('SELECT 42') == 42
        finally:
            await con.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_routine_result_set_boundaries(review_config):
    """Empty positions and heterogeneous results must never be merged."""
    async def scenario():
        mode = review_config.mode
        con = await asynckb.connect(**review_config.connection_kwargs())
        queries = (
            "SELECT 101 AS id, 'order A' AS label",
            "SELECT 101 AS id, CAST(500.00 AS NUMERIC(12,2)) AS amount",
        )
        try:
            for boundary in ('first', 'middle', 'last', 'all',
                             'column_count', 'column_type'):
                first, last = queries
                empty = 'SELECT 101 AS id WHERE 1=0'
                statements = {
                    'first': [empty, first],
                    'middle': [first, empty, last],
                    'last': [first, empty],
                    'all': [empty, empty],
                    'column_count': ['SELECT 101 AS id', first],
                    'column_type': [first, last],
                }[boundary]
                name = unique_object_name('boundary', mode)
                if mode == 'oracle':
                    body = ' '.join(
                        f'OPEN c FOR {query}; DBMS_SQL.RETURN_RESULT(c);'
                        for query in statements)
                    ddl = (f'CREATE PROCEDURE {name} AS '
                           f'c SYS_REFCURSOR; BEGIN {body} END;')
                else:
                    body = '; '.join(statements) + ';'
                    header = (f'CREATE PROCEDURE {name}()' if mode == 'mysql'
                              else f'CREATE PROCEDURE {name} AS')
                    ddl = f'{header} BEGIN {body} END'
                await con.execute(ddl)
                try:
                    query = f'CALL {name}()'
                    stmt = await con.prepare(query)
                    for run in (lambda: con.fetch(query), stmt.fetch,
                                lambda: con.fetchrow(query),
                                lambda: con.fetchval(query)):
                        with pytest.raises(
                            asynckb.UnsupportedClientFeatureError,
                            match='multiple result sets',
                        ):
                            await run()
                        assert await con.fetchval('SELECT 987') == 987
                finally:
                    await con.execute(f'DROP PROCEDURE {name}')
        finally:
            await con.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_pool_wrong_live_connection_type_is_closed_on_server(review_config):
    async def scenario():
        class Expected(asynckb.Connection):
            pass

        class Wrong(asynckb.Connection):
            pass

        observer = await asynckb.connect(**review_config.connection_kwargs())
        created = []

        async def connect(*args, **kwargs):
            con = await asynckb.connect(
                **review_config.connection_kwargs(),
                connection_class=Wrong if not created else Expected,
            )
            created.append((con, con.get_server_pid()))
            return con

        options = review_config.connection_kwargs()
        options.pop('timeout')
        pool = await asynckb.create_pool(
            **options, min_size=0, max_size=1,
            connection_class=Expected, connect=connect,
        )
        try:
            with pytest.raises(asynckb.InterfaceError,
                               match='expected pool connect'):
                await pool.acquire()
            wrong, pid = created[0]
            assert wrong.is_closed()
            for _ in range(100):
                if await observer.fetchval(
                    'SELECT count(*) FROM pg_stat_activity WHERE pid=$1', pid,
                ) == 0:
                    break
                await asyncio.sleep(0.01)
            else:
                pytest.fail('wrong connection left a server session')
            async with pool.acquire() as recovered:
                assert isinstance(recovered._con, Expected)
                assert await recovered.fetchval('SELECT 987') == 987
        finally:
            await pool.close()
            await observer.close()

    asyncio.run(scenario())


@pytest.mark.integration
@pytest.mark.parametrize('api', ['executemany', 'fetchmany', 'prepared'])
@pytest.mark.parametrize('interruption', ['timeout', 'cancel'])
def test_batch_execution_interruptions_preserve_rows(api, interruption):
    async def scenario():
        config = KESConfig.from_env('sqlserver')
        con = await asynckb.connect(**config.connection_kwargs())
        observer = await asynckb.connect(**config.connection_kwargs())
        name = unique_object_name('batch_interrupt', 'sqlserver')
        await con.execute(
            f'CREATE TABLE {name}(id INT PRIMARY KEY, label TEXT)'
        )
        try:
            for nested in (False, True):
                tx = con.transaction() if nested else None
                if tx:
                    await tx.start()
                    await con.execute(f"INSERT INTO {name} VALUES(1, 'outer')")
                query = (f'INSERT INTO {name} VALUES($1, $2); '
                         'SELECT pg_sleep($3)')
                stmt = await con.prepare(query) if api == 'prepared' else None
                records = [(2, 'first', 0.0), (3, 'second', 5.0)]

                async def run_batch():
                    options = {'timeout': 0.2 if interruption == 'timeout'
                               else 10}
                    if stmt:
                        return await stmt.executemany(records, **options)
                    return await getattr(con, api)(query, records, **options)

                task = asyncio.create_task(run_batch())
                try:
                    if interruption == 'cancel':
                        for _ in range(200):
                            waiting = await observer.fetchval(
                                "SELECT wait_event = 'PgSleep' "
                                'FROM pg_stat_activity WHERE pid=$1',
                                con.get_server_pid(),
                            )
                            if waiting:
                                break
                            if task.done():
                                await task
                                pytest.fail('batch completed before cancel')
                            await asyncio.sleep(0.01)
                        else:
                            pytest.fail('batch did not reach pg_sleep')
                        task.cancel()
                    expected_error = (asyncio.CancelledError
                                      if interruption == 'cancel'
                                      else asyncio.TimeoutError)
                    with pytest.raises(expected_error):
                        await task
                    assert con.is_in_transaction() is nested
                    assert con._top_xact is tx
                    rows = await con.fetch(f'SELECT * FROM {name} ORDER BY id')
                    assert [tuple(row) for row in rows] == (
                        [(1, 'outer')] if nested else [])
                    if tx:
                        await tx.commit()
                    assert await con.fetchval('SELECT 987') == 987
                    await con.execute(f'DELETE FROM {name}')
                finally:
                    if not task.done():
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                    if con.is_in_transaction():
                        await con.execute('ROLLBACK')
        finally:
            await con.execute(f'DROP TABLE {name}')
            await con.close()
            await observer.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_batch_finalize_timeout_rolls_back_written_rows():
    async def scenario():
        class SlowFinalize(asynckb.Connection):
            delay_finalize = False

            async def execute(self, query, *args, **kwargs):
                if (self.delay_finalize
                        and query.startswith(('COMMIT', 'RELEASE SAVEPOINT'))):
                    await asyncio.sleep(1)
                return await super().execute(query, *args, **kwargs)

        con = await asynckb.connect(
            **KESConfig.from_env('sqlserver').connection_kwargs(),
            connection_class=SlowFinalize,
        )
        name = unique_object_name('finalize_timeout', 'sqlserver')
        await con.execute(f'CREATE TABLE {name}(id INT PRIMARY KEY)')
        try:
            for nested in (False, True):
                tx = con.transaction() if nested else None
                if tx:
                    await tx.start()
                    await con.execute(f'INSERT INTO {name} VALUES(1)')
                con.delay_finalize = True
                with pytest.raises(asyncio.TimeoutError):
                    await con.executemany(f'INSERT INTO {name} VALUES($1)',
                                          [(2,), (3,)], timeout=0.1)
                con.delay_finalize = False
                assert con.is_in_transaction() is nested
                assert con._top_xact is tx
                rows = await con.fetch(f'SELECT id FROM {name}')
                assert [tuple(row) for row in rows] == ([(1,)] if tx else [])
                if tx:
                    await tx.rollback()
                assert await con.fetchval('SELECT 987') == 987
        finally:
            con.delay_finalize = False
            if con.is_in_transaction():
                await con.execute('ROLLBACK')
            await con.execute(f'DROP TABLE {name}')
            await con.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_transaction_start_failure_recovers_on_live_connection(review_config):
    async def scenario():
        class RejectBegin(asynckb.Connection):
            reject_begin = False

            async def execute(self, query, *args, **kwargs):
                if self.reject_begin and query.startswith('BEGIN'):
                    self.reject_begin = False
                    query = 'BEGIN TRANSACTION ISOLATION LEVEL invalid'
                return await super().execute(query, *args, **kwargs)

        con = await asynckb.connect(**review_config.connection_kwargs(),
                                    connection_class=RejectBegin)
        name = unique_object_name('begin_failure', review_config.mode)
        await con.execute(f'CREATE TABLE {name}(id INT)')
        try:
            con.reject_begin = True
            failed = con.transaction()
            with pytest.raises(asynckb.PostgresError):
                await failed.start()
            assert con._top_xact is None
            assert not con.is_in_transaction()
            async with con.transaction():
                await con.execute(f'INSERT INTO {name} VALUES(1)')
            tx = con.transaction()
            await tx.start()
            await con.execute(f'INSERT INTO {name} VALUES(2)')
            await tx.rollback()
            assert await con.fetchval(f'SELECT id FROM {name}') == 1
            assert con._top_xact is None
            assert not con.is_in_transaction()
        finally:
            await con.execute(f'DROP TABLE {name}')
            await con.close()

    asyncio.run(scenario())


@pytest.mark.unit
@pytest.mark.parametrize('nested', [False, True])
@pytest.mark.parametrize('cancelled', [False, True])
def test_batch_recovery_timeout_terminates_without_masking_error(
        nested, cancelled):
    async def scenario():
        original = (asyncio.CancelledError() if cancelled
                    else asyncio.TimeoutError())

        class Protocol:
            queries_count = 0

            def _get_timeout(self, timeout):
                return timeout

            async def bind_execute_many(self, *args):
                raise original

        class FakeConnection:
            _kes_mode = 'sqlserver'
            _protocol = Protocol()
            terminated = False

            def _get_unique_id(self, prefix):
                return 'recovery_savepoint'

            def is_in_transaction(self):
                return nested

            def is_closed(self):
                return self.terminated

            def terminate(self):
                self.terminated = True

            async def execute(self, query, *args, **kwargs):
                self._protocol.queries_count += 1
                if query.startswith('ROLLBACK'):
                    assert kwargs['timeout'] == 5
                    raise asyncio.TimeoutError('recovery timed out')

        con = FakeConnection()
        with pytest.raises(type(original)) as caught:
            await Connection._bind_execute_many(
                con, object(), [], timeout=1, return_rows=False)
        assert caught.value is original
        assert con.terminated

    asyncio.run(scenario())


@pytest.mark.integration
@pytest.mark.parametrize('api', ['connection', 'prepared'])
def test_batch_timeout_includes_savepoint_setup(api):
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')

        class SlowSavepointConnection(asynckb.Connection):
            async def execute(self, query, *args, **kwargs):
                if query.startswith('SAVEPOINT '):
                    await asyncio.sleep(0.15)
                return await super().execute(query, *args, **kwargs)

        con = await asynckb.connect(
            **KESConfig.from_env('sqlserver').connection_kwargs(),
            connection_class=SlowSavepointConnection)
        try:
            stmt = await con.prepare('SELECT CAST($1 AS INT)')
            async with con.transaction():
                with pytest.raises(asyncio.TimeoutError):
                    if api == 'connection':
                        await con.executemany('SELECT CAST($1 AS INT)',
                                              [(1,)], timeout=0.05)
                    else:
                        await stmt.executemany([(1,)], timeout=0.05)
                assert await con.fetchval('SELECT 42') == 42
        finally:
            await con.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_batch_timeout_after_begin_does_not_leave_open_transaction():
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')

        class SlowBeginConnection(asynckb.Connection):
            async def execute(self, query, *args, **kwargs):
                result = await super().execute(query, *args, **kwargs)
                if query == 'BEGIN TRANSACTION':
                    await asyncio.sleep(0.15)
                return result

        con = await asynckb.connect(
            **KESConfig.from_env('sqlserver').connection_kwargs(),
            connection_class=SlowBeginConnection)
        try:
            with pytest.raises(asyncio.TimeoutError):
                await con.executemany('SELECT CAST($1 AS INT)',
                                      [(1,)], timeout=0.05)
            assert not con.is_in_transaction()
            assert await con.fetchval('SELECT 42') == 42
        finally:
            await con.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_batch_cancellation_during_setup_recovers_transaction_state():
    """取消 SAVEPOINT/BEGIN 后回滚批处理且保留外层事务状态。"""
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')

        setup_started = asyncio.Event()

        class SlowSetupConnection(asynckb.Connection):
            async def execute(self, query, *args, **kwargs):
                result = await super().execute(query, *args, **kwargs)
                if query.startswith(('SAVEPOINT ', 'BEGIN TRANSACTION')):
                    setup_started.set()
                    await asyncio.sleep(10)
                return result

        con = await asynckb.connect(
            **KESConfig.from_env('sqlserver').connection_kwargs(),
            connection_class=SlowSetupConnection)
        try:
            for nested in (False, True):
                setup_started.clear()
                if nested:
                    transaction = con.transaction()
                    await transaction.start()
                task = asyncio.create_task(con.executemany(
                    'SELECT CAST($1 AS INT)', [(1,), (2,)]))
                await asyncio.wait_for(setup_started.wait(), timeout=2)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert con.is_in_transaction() is nested
                assert await con.fetchval('SELECT 42') == 42
                if nested:
                    await transaction.rollback()
        finally:
            await con.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_oracle_explicit_schema_prevents_shadow_table_writes():
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')
        config = KESConfig.from_env('oracle')
        schema = unique_object_name('schema', 'oracle')
        name = unique_object_name('shadow', 'oracle')
        admin = await asynckb.connect(**config.connection_kwargs())
        engine = create_async_engine(config.sqlalchemy_dsn())
        table = Table(name, MetaData(), Column('id', Integer), schema=schema)
        try:
            await admin.execute(f'CREATE SCHEMA {schema}')
            await admin.execute(f'CREATE TABLE public.{name}(id INT)')
            await admin.execute(f'INSERT INTO public.{name} VALUES (101)')
            async with engine.begin() as con:
                await con.run_sync(table.create)
                await con.execute(table.insert(), {'id': 202})
                result = await con.execute(select(table.c.id))
                assert result.scalar_one() == 202
                await con.execute(table.update().values(id=303))
                result = await con.execute(select(table.c.id))
                assert result.scalar_one() == 303
                await con.execute(table.delete())
                assert (await con.execute(select(table.c.id))).all() == []
                await con.run_sync(table.drop)
            assert await admin.fetchval(f'SELECT id FROM public.{name}') == 101
        finally:
            await engine.dispose()
            await admin.execute(f'DROP TABLE IF EXISTS public.{name}')
            await admin.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')
            await admin.close()

    asyncio.run(scenario())


@pytest.mark.integration
@pytest.mark.parametrize('mode', ['mysql', 'sqlserver'])
def test_sqlalchemy_native_time_and_uuid_round_trip(mode):
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')
        config = KESConfig.from_env(mode)
        type_ = (mysql.TIME(fsp=6) if mode == 'mysql'
                 else mssql.UNIQUEIDENTIFIER())
        table = Table(unique_object_name('native_type', mode), MetaData(),
                      Column('value', type_))
        values = ([datetime.time(12, 34, 56, 123456),
                   datetime.time(),
                   datetime.timedelta(hours=50, microseconds=123456),
                   datetime.timedelta(hours=-25), None] if mode == 'mysql'
                  else [uuid.UUID('12345678-1234-5678-1234-567812345678'),
                        None])
        engine = create_async_engine(config.sqlalchemy_dsn())
        try:
            async with engine.begin() as con:
                await con.run_sync(table.create)
                for value in values:
                    await con.execute(table.insert(), {'value': value})
                    result = await con.execute(select(table.c.value))
                    sqlalchemy_value = result.scalar_one()
                    assert sqlalchemy_value == value
                    assert type(sqlalchemy_value) is type(value)
                    raw = await con.get_raw_connection()
                    driver_value = await raw.driver_connection.fetchval(
                        f'SELECT value FROM {table.name}')
                    assert driver_value == value
                    assert type(driver_value) is type(value)
                    await con.execute(table.delete())
                    await raw.driver_connection.execute(
                        f'INSERT INTO {table.name} VALUES ($1)', value)
                    read_back = await con.scalar(select(table.c.value))
                    assert read_back == value
                    assert type(read_back) is type(value)
                    await con.execute(table.delete())
                await con.run_sync(table.drop)
        finally:
            await engine.dispose()

    asyncio.run(scenario())


@pytest.mark.integration
def test_sqlalchemy_sqlserver_bit_and_uuid_bind_result_types():
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')
        config = KESConfig.from_env('sqlserver')
        engine = create_async_engine(config.sqlalchemy_dsn())
        table = Table(
            unique_object_name('bit_uuid', 'sqlserver'), MetaData(),
            Column('enabled', mssql.BIT),
            Column('identifier', mssql.UNIQUEIDENTIFIER()),
        )
        identifier = uuid.UUID('12345678-1234-5678-1234-567812345678')
        try:
            async with engine.begin() as connection:
                await connection.run_sync(table.create)
                for enabled in (False, True):
                    await connection.execute(table.insert().values(
                        enabled=enabled, identifier=identifier))
                result = await connection.execute(
                    select(table.c.enabled, table.c.identifier)
                    .order_by(table.c.enabled))
                rows = result.all()
                assert rows == [(False, identifier), (True, identifier)]
                assert [type(row[0]) for row in rows] == [bool, bool]
                assert [type(row[1]) for row in rows] == [uuid.UUID, uuid.UUID]

                raw = await connection.get_raw_connection()
                driver = raw.driver_connection
                native_rows = await driver.fetch(
                    'SELECT CAST($1 AS BIT), CAST($2 AS UNIQUEIDENTIFIER)',
                    True, identifier,
                )
                assert native_rows[0][0] is True
                assert native_rows[0][1] == identifier
                assert type(native_rows[0][0]) is bool
                assert type(native_rows[0][1]) is uuid.UUID
                await connection.execute(table.delete())
                await driver.execute(
                    f'INSERT INTO {table.name} VALUES ($1, $2)',
                    False, identifier,
                )
                cross_read = (await connection.execute(select(table))).one()
                assert cross_read == (False, identifier)
                assert type(cross_read.enabled) is bool
                assert type(cross_read.identifier) is uuid.UUID
                await connection.run_sync(table.drop)
        finally:
            await engine.dispose()

    asyncio.run(scenario())


@pytest.mark.integration
def test_rewritten_cache_eviction_closes_old_server_statement(review_config):
    async def scenario():
        con = await asynckb.connect(
            **review_config.connection_kwargs(), statement_cache_size=1)
        marker = {'mysql': '?', 'oracle': ':value',
                  'sqlserver': '@value'}[review_config.mode]
        try:
            assert await con.fetchval(f'SELECT CAST({marker} AS INT)', 7) == 7
            old = next(con._stmt_cache.iter_statements())
            assert await con.fetchval('SELECT CAST($1 AS INT)', 9) == 9
            assert old.closed
            assert old.name not in con._named_statements
            assert await con.fetchval(
                'SELECT count(*) FROM pg_prepared_statements '
                'WHERE name = $1', old.name) == 0
        finally:
            await con.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_oracle_reflected_default_preserves_double_colon_literal():
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')
        config = KESConfig.from_env('oracle')
        name = unique_object_name('literal_default', 'oracle')
        engine = create_async_engine(config.sqlalchemy_dsn())
        try:
            async with engine.begin() as con:
                await con.exec_driver_sql(
                    f"CREATE TABLE {name}(label VARCHAR2(20) DEFAULT 'A::B', "
                    "status VARCHAR2(40) DEFAULT lower('NEW::STATUS'), "
                    f"CONSTRAINT ck_{name} CHECK (status <> 'old::status'))")
                columns = await con.run_sync(
                    lambda sync: inspect(sync).get_columns(name))
                assert columns[0]['default'] == "'A::B'"
                defaults = {column['name']: column['default']
                            for column in columns}
                assert 'NEW::STATUS' in defaults['status']
                checks = await con.run_sync(
                    lambda sync: inspect(sync).get_check_constraints(name))
                assert any('old::status' in item['sqltext'] for item in checks)
                await con.exec_driver_sql(f'INSERT INTO {name} DEFAULT VALUES')
                result = await con.exec_driver_sql(
                    f'SELECT label, status FROM {name}')
                assert result.one() == ('A::B', 'new::status')
                await con.exec_driver_sql(f'DROP TABLE {name}')
        finally:
            await engine.dispose()

    asyncio.run(scenario())


@pytest.mark.integration
@pytest.mark.parametrize('mode', ['mysql', 'oracle', 'sqlserver'])
def test_combined_mode_detection_types_transactions_and_statement_cache(mode):
    """一条业务流组合验证自动识别、类型、事务和缓存清理。"""
    async def scenario():
        if not os.environ.get('ASYNCKB_KES_PASSWORD'):
            pytest.skip('ASYNCKB_KES_PASSWORD is required')
        config = KESConfig.from_env(mode)
        engine = create_async_engine(config.sqlalchemy_dsn())
        table = Table(
            unique_object_name('combined_flow', mode), MetaData(),
            Column('id', Integer, primary_key=True),
            Column('amount', Numeric(38, 18)),
        )
        value = Decimal('12345678901234567890.123456789012345678')
        try:
            async with engine.begin() as con:
                await con.run_sync(table.create)
            async with engine.connect() as con:
                raw = await con.get_raw_connection()
                driver_con = raw.driver_connection
                assert driver_con.get_kes_mode() == mode
                async with con.begin():
                    await con.execute(table.insert(),
                                      {'id': 1, 'amount': value})
                try:
                    async with con.begin():
                        await con.execute(table.insert(),
                                          {'id': 2,
                                           'amount': Decimal('2')})
                        raise RuntimeError('rollback test row')
                except RuntimeError as error:
                    assert str(error) == 'rollback test row'
                result = await con.execute(
                    select(table.c.id, table.c.amount).where(
                        table.c.id == 1))
                row = result.one()
                assert row.id == 1
                assert row.amount == value
                assert type(row.amount) is Decimal
                assert await driver_con.fetchval(
                    f'SELECT amount FROM {table.name} WHERE id=$1', 1) == value
                cache_before = tuple(driver_con._stmt_cache.iter_statements())
                assert cache_before
                await con.exec_driver_sql('DEALLOCATE ALL')
                assert all(stmt.closed for stmt in cache_before)
                result = await con.execute(
                    select(table.c.amount).where(table.c.id == 1))
                assert result.scalar_one() == value
                assert await con.scalar(select(table.c.id).where(
                    table.c.id == 2)) is None
            async with engine.begin() as con:
                await con.run_sync(table.drop)
        finally:
            await engine.dispose()

    asyncio.run(scenario())
