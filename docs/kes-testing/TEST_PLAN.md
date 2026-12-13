# asynckb KES 测试方案

## 1. 目标与范围

验证 asynckb 0.31.0.post12 在 KES MySQL、Oracle、SQL Server 三模式下的
驱动 API、协议、类型/OID/Codec、事务、连接池、SQLAlchemy 异步方言和认证。
仅连接 KES，不把 PostgreSQL 或其他厂商数据库结果代作 KES 验收。
逐点输入、步骤、预期结果及源码见 [Word 测试方案](asynckb驱动测试方案.docx)、
[XMind 测试方案](asynckb驱动测试方案.xmind)和 [编号索引](TEST_CASE_INDEX.md)。
Word 沿用现有章节、段落及表格格式，XMind 沿用用户提供的驱动模板。

## 2. 当前基线

2026-12-10 删除 12 个与上游回归重复的通用测试后，保留 151 个 KB 测试点。
2026-12-13 修正 Oracle 具名占位符大小写并迁移方言目录后，实际重跑三模式功能与全部活动认证场景。
一个 KB 编号对应一个测试函数；参数组合形成不同 pytest 节点。保留原编号，不重排。

| 模块 | 测试点 | 参数化节点 | 本轮结果 |
| --- | ---: | ---: | --- |
| 连接与兼容模式 | 8 | 18 | 18 通过 |
| 协议自解析与异步调度 | 26 | 104 | 104 通过 |
| 数据类型、OID 与 Codec | 33 | 84 | 84 通过 |
| 查询执行、事务与语句资源 | 41 | 203 | 197 通过、6 预期失败 |
| 连接池 | 8 | 24 | 24 通过 |
| SQLAlchemy 异步方言 | 20 | 40 | 40 通过 |
| 用户认证与 MAC 信息上传 | 15 | 187 | 187 通过 |
| 合计 | 151 | 660 | 654 通过、6 预期失败、0 跳过、0 非预期失败 |

过程、函数、OUT 和多结果集归属查询执行模块；包身份归属连接模块。
性能与短时压力另计 7 场景、三模式 21 组，不与功能节点相加。
编号下细化 444 个设计场景，分别列输入、操作和预期；不把设计场景数当测试函数数。
设计源为 [TEST_DESIGNS.json](TEST_DESIGNS.json)，Word 和 XMind 从同一清单同步。
场景按行为组织：共用的连接、认证、连接池和资源管理只列一次；占位符、专有类型、
编解码、方言和过程语法中有实际差异时才分模式。执行环境覆盖三模式不代表需求必须拆三份。
参照 Rust，只在具体需求或功能分支标注“（本次适配）”，单个测试点名称不重复标注。
实际修改项、修改路径回归、原有能力回归及场景限制在设计清单中区分。
COPY 是原有功能通道回归，不作为新增适配子系统；过程场景按模式列在查询执行模块。
KES PG 连接另列 2 个测试点、4 个执行节点，使用独立配置和执行入口，
与上述三模式实测统计分别管理。

## 3. 场景取舍

此前精简 71 个测试点；本次另删除 12 个通用重复测试，包括通用握手超时、
基础 CRUD、COPY 基础链路、通知、通用类型和连接池等待/关闭边界。
这些原有功能由上游原生套件回归；KES 修改路径、模式差异及已修复缺陷仍保留测试。
本次删减及上游对应文件见 [本次删减清单](CASE_SCOPE_REDUCTION.json)。
此前删除主要为重复验证、通用上游工具边界和非核心框架场景，
不以凑到固定数量为目标。保留类型与 OID、codec、绑定、取消恢复、COPY、
嵌套事务、OUT 参数、Oracle DML 输出及 SQL Server ZIP 的两个多语句写法。
部分高级边界不再单列，不能宣称所有删除断言仍被覆盖。

删减编号、原因及保留关联项见 [删减清单](CASE_REDUCTION.json)，原测试和文档
可从备份恢复。Alembic、部分流式/跨 schema 反射及 PAM/BSD 环境检查退出活动
测试点，不代表删除驱动功能，也不代表认证登录成功。

## 4. 环境

| 模式 | 地址 | 数据库 | KES 版本 |
| --- | --- | --- | --- |
| MySQL | 127.0.0.1:54321 | test | V009R003C018 |
| Oracle | 127.0.0.1:54322 | test | V009R002C016 |
| SQL Server | 127.0.0.1:54323 | test | V009R004C019 |

驱动运行平台包括 Linux x86_64 与 Windows x64。Linux 使用 CPython 3.10.12；
Windows 使用 CPython 3.9 及当前支持版本、MSVC 和默认 Proactor 事件循环，
连接三种 KES 模式执行可移植用例。peer、ident 和隔离 HBA 等平台专用认证场景
按其运行环境单独组织。平台指运行 Python 驱动的客户端，不仅是数据库服务器。
发行声明 Python >=3.9；测试场景同时覆盖显式非适配模式拒绝和服务端 PG 模式
检测结果归一化，详见连接与兼容模式用例。
配置入口为 `tests/kes/support/config.py`，密码由 `ASYNCKB_KES_PASSWORD` 设置。
使用当前 schema，不要求创建驱动同名数据库或 schema。
账号应有临时对象及认证管理权限；ROWVERSION 在从 master 创建的唯一临时业务
数据库中测试并清理。外部认证服务由隔离测试构造，不修改宿主机 PAM。

### KES PG 模式连接

用例包为 `tests/kes_pg_mode/test_kes_pg_mode.py`。
PG-CONN-001 验证不指定兼容模式时自动识别、参数查询和连接关闭；
PG-CONN-002 分别指定 MySQL、Oracle、SQL Server 模式，验证模式不匹配时
拒绝连接、清理失败会话，已有观察连接仍可查询。
目标必须为 KES 的 PostgreSQL 兼容模式实例，原生 PostgreSQL 回归另行组织。
专用端口使用 `ASYNCKB_KES_PG_PORT`，其余配置和独立执行说明见
[KES PG 用例说明](../../tests/kes_pg_mode/README.md)。

## 5. 执行与追溯

```bash
python3 tools/check_test_traceability.py
python3 -m pytest tests/kes --kes-mode all --collect-only -q

# 现有实例功能及密码认证，临时角色和 HBA 退出时恢复。
ASYNCKB_KES_PASSWORD='<测试密码>' PYTHONPATH=. python3 -m pytest tests/kes \
  --kes-mode all --kes-auth-configure-server \
  --ignore=tests/kes/authentication/test_external_authentication.py \
  --ignore=tests/kes/authentication/test_mac.py \
  --ignore=tests/kes/authentication/test_mac_whitelist.py \
  -q --assert=rewrite -rs -o junit_family=legacy \
  --junitxml=full-suite-results.xml

# 独立认证，需要非 root Linux 用户、unshare 和 iproute2。
python3 -m pip install -r tests/kes/authentication/requirements.txt
PYTHONPATH=. python3 -m tests.kes.authentication.run_isolated \
  --kes-mode all -rs -o junit_family=legacy \
  --junitxml=isolated-suite-results.xml
```

本轮两批实际执行结果为 `606 passed, 6 xfailed` 和 `48 passed`，共 660 项。
原始 JUnit 和日志位于 `regression-20261213/`；已有截图和性能记录保留原实测日期，当前统计见 CURRENT_SCOPE_RESULTS.json。
认证准备、依赖和恢复说明见 [认证 README](../../tests/kes/authentication/README.md)。
不启用专项时的默认跳过不能作为已完成证据。

## 6. 性能与短时压力

| 编号 | 场景 | 输入 |
| --- | --- | --- |
| PERF-001 | 单连接参数化查询，关闭缓存 | cache=0，10 秒 |
| PERF-002 | 单连接参数化查询，开启缓存 | cache=100，10 秒 |
| PERF-003 | 连接池低并发查询 | 池 8、任务 1，10 秒 |
| PERF-004 | 连接池等容量并发 | 池 8、任务 8，10 秒 |
| PERF-005 | 超过池容量并发 | 池 8、任务 32，10 秒 |
| PERF-006 | 持续并发查询 | 池 8、任务 32，120 秒 |
| PERF-007 | 并发提交和回滚 | 池 8、任务 32，10 秒 |

逐次校验返回值，记录吞吐、P50/P95/P99 和错误；事务最终行数等于成功提交数。
验证池占满后的超时恢复，关闭后检查会话、测试表及客户端资源。
三模式 21 组完成，1,901,403 次操作、0 错误，事务与清理核对通过。
未约定绝对速度门槛；120 秒短压不替代 24 小时长稳，不推定生产容量或无泄漏。
步骤和结果见 [性能说明](PERFORMANCE_TESTING.md)、[实测结果](PERFORMANCE_RESULTS.md)。

## 7. 判定与限制

返回值、Python 类型、异常、数据库状态及资源状态断言须满足，不能用无报错
代替核对，也不能为通过而跳过 codec 或类型错误。
六项严格预期失败仅限三模式、缓存 0/100 的 OUT/INOUT 与多结果集组合，
只接受 `ProtocolError`；不计功能通过，其他异常或意外成功须重新分析。

基础 CALL 输出及 Oracle 匿名块内 INSERT/UPDATE/DELETE RETURNING INTO 已验证。
多语句接口不保留结果集分组和空结果边界，不提供 `nextset()`。
SQL Server CALL 标量函数不取得目标返回值时使用 SELECT 调用；Oracle 独立 DML
RETURNING INTO 与匿名块执行不能混同。

PAM/BSD、国密、真实主备切换、网络故障注入、生产外部认证集群、全平台矩阵及
24 小时长稳不由本轮结果推定通过。MAC 是信息上传，不是独立密码算法；
HBA/SSO 验证不等于登录审计展示验证。

### 原生 PostgreSQL 上游用例回归

参照 Rust 已评审测试方案，在同一原生 PostgreSQL 实例分别运行原版 asyncpg
与 asynckb 的上游运行时用例。原版为 asyncpg 0.31.0，改造版为
asynckb 0.31.0.post12；两者使用相同 Python、客户端操作系统和数据库实例。
asynckb 测试副本只修改导入名，以及明确断言 `asyncpg` 模块名的对象文案；SQL、
数据和功能断言保持不变。共执行 22 个运行时测试文件，排除仅执行静态检查的
`test__sourcecode.py`。

| 驱动 | 通过 | 跳过 | 失败 | subTest 通过 |
| --- | ---: | ---: | ---: | ---: |
| asyncpg 0.31.0 | 308 | 4 | 0 | 643 |
| asynckb 0.31.0.post12 | 308 | 4 | 0 | 643 |

逐项结果差异为 0。4 项跳过为 3 个因未安装 `k5test` 的 Kerberos 用例，以及
1 个 Windows 专用 SSPI 用例。两边均出现 4 条 asyncio 资源清理警告。
该结果验证原生 PostgreSQL 上游用例覆盖的驱动原有行为，不代表 KES 三模式验收。
完整实测和执行产物见
[原生 PostgreSQL 回归记录](NATIVE_POSTGRESQL_REGRESSION.md)。

2026-12-08 的 MySQL、Oracle、SQL Server 统计来自把选定 PostgreSQL 上游 SQL
运行在 KES 兼容模式上的差异调查。它不能代表驱动连接原生 PostgreSQL 时的回归结果；
旧日志和 JUnit 保留于 `regression-20261208/upstream/`，说明见
[KES 模式差异调查](UPSTREAM_REGRESSION.md)。

Word 的“7.5 上游原生用例（原有功能回归）”和 XMind 的
“测试方案设计／功能测试／非需求模块／上游原生用例（原有功能回归）”
按 Rust 模板列出验证、验证条件和实测记录。
修改影响：原生对照没有新增失败或结果差异，运行时失败项为 0；
SQLAlchemy 新方言在 KES 专项独立验证。执行入口为
`tools/run_pg_upstream_comparison.py`；两边原始日志、JUnit、源码调整补丁和比较结果
位于 `pg-upstream-20261210/native/`。KES 模式上的历史差异调查与该原生回归分开记录。

## 8. 证据与同步

[本轮证据](../_static/kes-testing/regression-20261213/)包含两批原始 JUnit、合并报告、
151 个点清单、660 个执行结果、源码摘要和完整执行日志。此前部署截图保留原日期。
原生 PostgreSQL 对照 XML 和逐项结果位于
`../_static/kes-testing/pg-upstream-20261210/native/`。性能证据仍为
`docs/_static/kes-testing/performance/results-20261119.json`。

```bash
python3 -m pip install -r tools/requirements-test-docs.txt
PYTHONPATH=. python3 tools/apply_kes_test_review.py
```

同步工具修改现有 Word 正文，不重新设计布局；XMind 使用已评审 Rust 模板的主题及左右布局。
右侧为测试方案设计，左侧为测试环境和需求分析；需求分析按模板保留原始需求、
需求分解表、关联功能分析、使用约束、需求列表与用例对应及测试重点分析。
工具读取历史执行记录，仅允许在 CASE_SCOPE_REDUCTION.json 明确登记的退役节点退出
现行统计；未知节点、重复节点及缺失结果仍报错。原始执行证据不因方案整理而改写。
