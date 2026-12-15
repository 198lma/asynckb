# asynckb KES 功能覆盖矩阵

2026-12-15 现行范围：151 个功能测试点、365 个设计场景、663 个参数化节点。
本轮修复评审问题后，实际重跑三模式功能及认证测试，证据见 `docs/_static/kes-testing/review-20261215/`。
逐项源码和编号以 [测试点索引](TEST_CASE_INDEX.md)及 manifest 为准。
验证拒绝或限制的测试通过，不代表受限功能可用。

| 模块 | 点/节点 | 主要保留内容 |
| --- | --- | --- |
| CONN 连接与兼容模式 | 8/18 | 模式识别、service/passfile、DSN 优先级、非法显式模式拒绝、独立包及方言身份 |
| PROTO 协议与异步调度 | 26/104 | 占位符及编号边界、参数名大小写、注释保护、表达式/多语句实际执行差异、COPY 回归、通知与取消 |
| TYPE 类型/OID/Codec | 33/84 | 真实类型目录、动态 OID、原生类型、自定义/重置 codec、复杂类型及边界 |
| EXEC 查询/事务/语句资源 | 41/203 | CRUD、批量、Cursor、事务/保存点、隔离、缓存失效、语句回收、过程/函数/OUT、多语句 |
| POOL 连接池 | 8/27 | 容量、获取超时、初始化/归还失败清理、断链重建、取消及并发事务 |
| SA SQLAlchemy 方言 | 20/40 | 统一 URL、类型编译/反射、CRUD、事务、缓存及 pre-ping |
| AUTH 认证与 MAC | 15/187 | SCRAM/MD5/Cleartext/trust、拒绝规则、密码来源、cert/peer/LDAP/RADIUS/ident、HBA/SSO MAC |

本轮实际回归 663 通过，无预期失败、无跳过、无非预期失败；评审专项另有 75 项通过。
其中 6 个 OUT/INOUT 与多结果集组合通过明确拒绝及错误后连接可复用的断言，
不表示支持该组合。单结果行接口遇到多个结果集抛出 UnsupportedClientFeatureError。

MySQL 保留整数/无符号、枚举/集合、二进制、JSON、TIME duration 等原生类型；
Oracle 保留 NUMBER、日期时间/间隔、ROWID/UROWID、BFILE/BLOB、CALL 和匿名块
DML 输出；SQL Server 保留数值/金额、字符、日期时间、UNIQUEIDENTIFIER、
VARBINARY、ROWVERSION 及 ZIP 的两个多语句写法。

性能另计 7 场景、三模式 21 组，见 [性能结果](PERFORMANCE_RESULTS.md)。
120 秒持续负载不是 24 小时长稳或生产容量保证。

此前精简删除 71 点，包括重复冒烟、部分通用工具边界及非核心框架场景。
Alembic、部分流式反射和 PAM/BSD 环境检查不再单列验收；本轮保留同名表跨 Schema 隔离、多主机回退及重建后的模式/Codec 核对。
删除原因和部分关联保留项见 [删减清单](CASE_REDUCTION.json)，不能据关联项
推定被删断言全部仍有覆盖。Druid/JDBC 监控 Servlet、SQL 防火墙、XA 等不是
asynckb 驱动必测功能。

国密、全平台/补丁矩阵、真实主备切换、网络故障注入、长稳及生产外部认证设施
不在本轮验收范围。PAM/BSD 登录未验证，MAC 不等于密码认证算法。

Windows 平台配置及执行入口见 [平台说明](WINDOWS_TESTING.md)，
本轮三模式实测统计使用 Linux 客户端。
KES PG 连接另列 PG-CONN-001／002，共 2 点、4 节点，用例包为
`tests/kes_pg_mode/test_kes_pg_mode.py`，不并入上述三模式实测统计。

原生 PostgreSQL 回归在同一实例对照运行两套驱动的 22 个上游运行时测试文件，
两边均为 308 通过、4 跳过、0 失败，逐项差异为 0；详见
[原生回归记录](NATIVE_POSTGRESQL_REGRESSION.md)。
此前在 KES 三模式运行七个上游文件的差异调查独立保留，见
[KES 模式差异调查](UPSTREAM_REGRESSION.md)。SQL Server 大批量迭代器事务
保存点问题已修复，KB-EXEC-034 的 12 项异常及提交／回滚回归通过。

本次再删除 12 个重复通用测试，编号与上游对应文件见 [删减清单](CASE_SCOPE_REDUCTION.json)。
XMind 按 Rust 模板在需求分解或功能分支标注“（本次适配）”，不逐个标注测试点。
