# KES PG 模式连接

独立验证 KES 的 PostgreSQL 兼容模式，不改变三种适配模式的历史实测统计。
测试会先核对 `SHOW DATABASE_MODE`，不能用原生 PostgreSQL 替代该实例。

| 编号 | 用例 | 预期结果 |
| --- | --- | --- |
| PG-CONN-001 | 自动识别、参数绑定、查询和关闭连接 | 不传 `kes_mode`，识别结果为 `None`；2 + 5 返回 7；连接正常关闭 |
| PG-CONN-002 | 分别显式指定 mysql、oracle、sqlserver | 抛出模式不匹配异常；失败连接不遗留服务端会话；观察连接仍可查询 |

配置 `ASYNCKB_KES_PG_PORT` 和 `ASYNCKB_KES_PG_PASSWORD`。
主机、用户、数据库分别使用 `ASYNCKB_KES_PG_HOST`、
`ASYNCKB_KES_PG_USER`、`ASYNCKB_KES_PG_DATABASE`；未指定时沿用
`ASYNCKB_KES_HOST`、`ASYNCKB_KES_USER`、`ASYNCKB_KES_DATABASE`，
默认值依次为 `127.0.0.1`、`system`、`test`。
密码也可沿用 `ASYNCKB_KES_PASSWORD`。观察账号需要能够查询
`pg_stat_activity` 中本账号的会话。

该目录不属于默认三模式测试入口，执行时使用下面的命令：

```bash
python3 -m pytest tests/kes_pg_mode/test_kes_pg_mode.py -q
```

共 2 个测试点、4 个执行节点。执行这些用例需要提供专用 KES PG 实例配置；端口配置错误、服务端并非 KES PG 模式或断言不满足时，测试失败。
