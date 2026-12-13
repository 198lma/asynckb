"""Connection scenarios for a dedicated KES PostgreSQL-mode instance."""

import asyncio
import os
import uuid

import asynckb
import pytest


@pytest.fixture
def kes_pg_options():
    port = os.environ.get("ASYNCKB_KES_PG_PORT")
    password = os.environ.get(
        "ASYNCKB_KES_PG_PASSWORD", os.environ.get("ASYNCKB_KES_PASSWORD")
    )
    if not port or password is None:
        pytest.skip(
            "Dedicated KES PG instance required: set ASYNCKB_KES_PG_PORT "
            "and ASYNCKB_KES_PG_PASSWORD (or ASYNCKB_KES_PASSWORD)"
        )
    return {
        "host": os.environ.get(
            "ASYNCKB_KES_PG_HOST",
            os.environ.get("ASYNCKB_KES_HOST", "127.0.0.1"),
        ),
        "port": int(port),
        "user": os.environ.get(
            "ASYNCKB_KES_PG_USER", os.environ.get("ASYNCKB_KES_USER", "system")
        ),
        "password": password,
        "database": os.environ.get(
            "ASYNCKB_KES_PG_DATABASE",
            os.environ.get("ASYNCKB_KES_DATABASE", "test"),
        ),
        "timeout": 10,
        "command_timeout": 10,
    }


async def assert_kes_pg_server(connection):
    # Native PostgreSQL rejects this SHOW and cannot replace KES PG here.
    mode = await connection.fetchval("SHOW DATABASE_MODE")
    assert str(mode).strip().lower() in {"pg", "postgres", "postgresql"}


@pytest.mark.case_id("PG-CONN-001")
@pytest.mark.integration
def test_kes_pg_auto_detection_query_and_close(kes_pg_options):
    """测试点：KES PG 模式自动识别后使用原生路径绑定参数并正常关闭。"""
    async def scenario():
        connection = await asynckb.connect(**kes_pg_options)
        try:
            await assert_kes_pg_server(connection)
            assert connection.get_kes_mode() is None
            row = await connection.fetchrow(
                "SELECT $1::integer + $2::integer AS total", 2, 5
            )
            assert row["total"] == 7
        finally:
            await connection.close()
        assert connection.is_closed()

    asyncio.run(scenario())


@pytest.mark.case_id("PG-CONN-002")
@pytest.mark.integration
@pytest.mark.parametrize("wrong_mode", ["mysql", "oracle", "sqlserver"])
def test_kes_pg_rejects_wrong_mode_without_session_leak(
    kes_pg_options, wrong_mode,
):
    """测试点：KES PG 实例拒绝显式指定其他模式，失败连接不遗留会话。"""
    async def scenario():
        observer = await asynckb.connect(**kes_pg_options)
        application_name = "kes_pg_mismatch_" + uuid.uuid4().hex
        unexpected_connection = None
        try:
            await assert_kes_pg_server(observer)
            try:
                with pytest.raises(
                    asynckb.ClientConfigurationError,
                    match="does not match the connected KingbaseES instance",
                ):
                    unexpected_connection = await asynckb.connect(
                        **kes_pg_options,
                        kes_mode=wrong_mode,
                        server_settings={"application_name": application_name},
                    )
            finally:
                if unexpected_connection is not None:
                    await unexpected_connection.close()

            # Allow the server to finish processing the connection shutdown.
            for _ in range(20):
                remaining = await observer.fetchval(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE application_name = $1",
                    application_name,
                )
                if remaining == 0:
                    break
                await asyncio.sleep(0.1)
            assert remaining == 0
            assert await observer.fetchval("SELECT 1") == 1
        finally:
            await observer.close()

    asyncio.run(scenario())
