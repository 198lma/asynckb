"""Regression tests for GitHub codec issues #14 through #20."""

import asyncio
import datetime
from decimal import Decimal
import os
import uuid

import asynckb
from asynckb import kes
from asynckb.protocol.protocol import ConnectionSettings
import pytest
from tests.kes.support.config import KESConfig


@pytest.mark.unit
@pytest.mark.parametrize('decode', [
    kes._decode_mysql_bit, kes._decode_sqlserver_binary_text,
])
def test_hex_binary_accepts_odd_digits_and_rejects_invalid_text(decode):
    for text, expected in [
        ('0x0', b'\x00'), ('0x1', b'\x01'), ('0x01', b'\x01'),
        ('0x1ff', b'\x01\xff'), ('0X0a', b'\x0a'), ('0x', b''),
    ]:
        assert decode(text) == expected
    with pytest.raises(ValueError):
        decode('0x1gg')


@pytest.mark.unit
def test_naive_time_rejects_timezone_aware_parameters():
    with pytest.raises(TypeError, match='offset-naive'):
        kes._encode_time(datetime.time(12, tzinfo=datetime.timezone.utc))
    assert kes._encode_time(datetime.time(12, 1, 2)) == '12:01:02'


@pytest.mark.unit
@pytest.mark.parametrize('text', [
    '2026-01-01', '2026-01-01 00:00:00', '2026-01-01T12:34:56.1',
])
def test_date_scalar_and_tuple_decoders_accept_timestamp_text(text):
    assert kes._decode_date(text) == datetime.date(2026, 1, 1)
    _, decode = kes._adapt_date_tuple_codec(lambda v: v, lambda v: v)
    assert decode(text) == (9497,)


@pytest.mark.unit
@pytest.mark.parametrize('suffix,offset', [
    ('+08:00', 480), ('-05:30', -330), ('Z', 0), ('', None),
])
@pytest.mark.parametrize('fraction,microseconds', [
    ('1', 100000), ('1234567', 123456),
])
def test_fractional_seconds_preserve_timezone(
        suffix, offset, fraction, microseconds):
    tz = (datetime.timezone(datetime.timedelta(minutes=offset))
          if offset is not None else None)
    text = '2026-01-01 12:34:56.' + fraction + suffix
    assert kes._decode_datetime(text) == datetime.datetime(
        2026, 1, 1, 12, 34, 56, microseconds, tzinfo=tz)
    normalized = kes._normalize_fractional_seconds(text)
    assert normalized == (
        '2026-01-01 12:34:56.' + str(microseconds).zfill(6)
        + ('+00:00' if suffix == 'Z' else suffix))
    assert kes._decode_time('12:34:56.' + fraction + suffix) == (
        datetime.time(12, 34, 56, microseconds, tzinfo=tz))


@pytest.mark.unit
@pytest.mark.parametrize('text', ['not a date', '2026-01-01 12:34:56.xZ'])
def test_invalid_datetime_is_not_silently_normalized(text):
    with pytest.raises(ValueError):
        kes._decode_datetime(text)


@pytest.mark.unit
@pytest.mark.parametrize('text,expected', [
    ('+000000001 02:03:04.123456789',
     datetime.timedelta(days=1, hours=2, minutes=3, seconds=4,
                        microseconds=123456)),
    ('-000000001 02:03:04.123456789',
     -datetime.timedelta(days=1, hours=2, minutes=3, seconds=4,
                         microseconds=123456)),
    ('0 00:00:00', datetime.timedelta(0)),
    ('-0 00:00:00.000001', datetime.timedelta(microseconds=-1)),
    ('+02 01:02:03.1',
     datetime.timedelta(days=2, hours=1, minutes=2, seconds=3,
                        microseconds=100000)),
])
def test_oracle_day_second_interval_decodes_to_timedelta(text, expected):
    encode, decode, _ = kes._ORACLE_CODECS['sys', 'dsinterval']
    result = decode(text)
    assert type(result) is datetime.timedelta
    assert result == expected
    assert decode(encode(result)) == expected


@pytest.mark.unit
@pytest.mark.parametrize('text', [
    'not an interval', '1 24:00:00', '1 00:60:00', '1 00:00:60',
    '1 00:00:00.1234567890',
])
def test_oracle_day_second_interval_rejects_invalid_text(text):
    _, decode, _ = kes._ORACLE_CODECS['sys', 'dsinterval']
    with pytest.raises(ValueError):
        decode(text)


@pytest.mark.unit
@pytest.mark.parametrize('value', [
    uuid.UUID('550e8400-e29b-41d4-a716-446655440000'),
    '550E8400-E29B-41D4-A716-446655440000',
    '550e8400e29b41d4a716446655440000',
])
def test_sqlserver_uuid_accepts_objects_and_valid_strings(value):
    encode, decode, _ = kes._SQLSERVER_CODECS['sys', 'uniqueidentifier']
    text = encode(value)
    assert text == '550e8400-e29b-41d4-a716-446655440000'
    assert decode(text) == uuid.UUID(text)


@pytest.mark.unit
def test_sqlserver_uuid_rejects_invalid_strings_and_other_types():
    with pytest.raises(ValueError):
        kes._encode_uuid('not-a-uuid')
    with pytest.raises(TypeError):
        kes._encode_uuid(123)


@pytest.mark.unit
def test_boolean_text_is_case_insensitive_but_strict():
    for text in ['1', 't', 'T', 'true', 'True', 'TRUE', ' True ']:
        assert kes._decode_boolean(text) is True
    for text in ['0', 'f', 'F', 'false', 'False', 'FALSE', ' False ']:
        assert kes._decode_boolean(text) is False
    for text in ['', 'yes', '10', 'truth']:
        with pytest.raises(ValueError):
            kes._decode_boolean(text)


@pytest.mark.unit
@pytest.mark.parametrize('suffix,minutes', [
    ('+08:00', 480), ('-05:30', -330), ('Z', 0),
])
def test_sqlserver_datetimeoffset_preserves_offset(suffix, minutes):
    encode, decode, _ = kes._SQLSERVER_CODECS['sys', 'datetimeoffset']
    value = decode('2026-01-01 12:34:56.1234567' + suffix)
    expected = datetime.datetime(
        2026, 1, 1, 12, 34, 56, 123456,
        tzinfo=datetime.timezone(datetime.timedelta(minutes=minutes)))
    assert value == expected
    assert value.utcoffset() == expected.utcoffset()
    assert decode(encode(value)) == expected
    with pytest.raises(TypeError):
        encode(datetime.datetime(2026, 1, 1))
    with pytest.raises(TypeError):
        encode('2026-01-01')


@pytest.mark.unit
def test_sqlserver_datetimeoffset_registers_discovered_oid():
    settings = ConnectionSettings()
    kes.register_codecs(settings, [
        {'oid': 90001, 'schema_name': 'sys', 'type_name': 'uniqueidentifier'},
        {'oid': 90002, 'schema_name': 'sys', 'type_name': 'datetimeoffset'},
    ], 'sqlserver')
    assert settings.get_data_codec(90002, 0) is not None
    assert settings.get_data_codec(90003, 0) is None


def _config(mode):
    if not os.environ.get('ASYNCKB_KES_PASSWORD'):
        pytest.skip('ASYNCKB_KES_PASSWORD is required')
    return KESConfig.from_env(mode)


@pytest.mark.integration
@pytest.mark.parametrize('locale', ['C', 'en_US.UTF-8', 'zh_CN.UTF-8'])
@pytest.mark.parametrize('type_name,large', [
    ('money', '922337203685477.5807'), ('smallmoney', '214748.3647'),
])
def test_sqlserver_money_round_trip_is_locale_independent(
        locale, type_name, large):
    async def scenario():
        con = await asynckb.connect(**_config('sqlserver').connection_kwargs())
        try:
            await con.fetchval("SELECT set_config('lc_monetary',$1,false)",
                               locale)
            assert await con.fetchval('SHOW lc_monetary') == locale
            query = f'SELECT CAST($1 AS sys.{type_name})'
            for text in ['1234.5678', '-1234.5678', '0.0000', large]:
                value = Decimal(text)
                result = await con.fetchval(query, value)
                assert type(result) is Decimal
                assert result == value
            await con.set_type_codec(type_name, schema='sys', encoder=str,
                                     decoder=str, format='text')
            assert await con.fetchval(query, Decimal('1234.5678')) == (
                '1234.5678')
        finally:
            await con.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_oracle_interval_driver_and_sqlalchemy_round_trip():
    from sqlalchemy import bindparam, select
    from sqlalchemy.dialects.oracle import INTERVAL
    from sqlalchemy.ext.asyncio import create_async_engine

    async def scenario():
        config = _config('oracle')
        con = await asynckb.connect(**config.connection_kwargs())
        engine = create_async_engine(config.sqlalchemy_dsn())
        try:
            async with engine.connect() as orm:
                for value in [datetime.timedelta(0),
                              datetime.timedelta(days=3, seconds=4),
                              datetime.timedelta(microseconds=-1),
                              -datetime.timedelta(days=2, microseconds=123)]:
                    result = await con.fetchval(
                        'SELECT CAST($1 AS INTERVAL DAY TO SECOND) FROM dual',
                        value)
                    assert type(result) is datetime.timedelta
                    assert result == value
                    result = await orm.scalar(select(bindparam(
                        'value', type_=INTERVAL())), {'value': value})
                    assert type(result) is datetime.timedelta
                    assert result == value
        finally:
            await engine.dispose()
            await con.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_sqlserver_uuid_string_parameters_round_trip():
    async def scenario():
        con = await asynckb.connect(**_config('sqlserver').connection_kwargs())
        try:
            expected = uuid.UUID('550e8400-e29b-41d4-a716-446655440000')
            query = 'SELECT CAST($1 AS sys.uniqueidentifier)'
            for value in [expected, str(expected), expected.hex]:
                result = await con.fetchval(query, value)
                assert isinstance(result, uuid.UUID)
                assert result == expected
            for value in ['not-a-uuid', 123]:
                with pytest.raises(asynckb.DataError):
                    await con.fetchval(query, value)
            assert await con.fetchval('SELECT 1') == 1
        finally:
            await con.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_sqlserver_datetimeoffset_round_trip_when_server_provides_type():
    async def scenario():
        con = await asynckb.connect(**_config('sqlserver').connection_kwargs())
        try:
            exists = await con.fetchval(
                "SELECT count(*) FROM pg_catalog.pg_type t "
                "JOIN pg_catalog.pg_namespace n ON n.oid=t.typnamespace "
                "WHERE n.nspname='sys' AND t.typname='datetimeoffset'")
            if not exists:
                pytest.skip('server does not provide sys.datetimeoffset')
            for minutes in [480, -330, 0]:
                value = datetime.datetime(
                    2026, 1, 1, 12, 34, 56, 123456,
                    tzinfo=datetime.timezone(
                        datetime.timedelta(minutes=minutes)))
                result = await con.fetchval(
                    'SELECT CAST($1 AS sys.datetimeoffset)', value)
                assert result == value
                assert result.utcoffset() == value.utcoffset()
        finally:
            await con.close()

    asyncio.run(scenario())
