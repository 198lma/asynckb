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
2026-12-15 修复评审问题后，实际重跑三模式功能与全部活动认证场景。下表为该日期的执行结果；评审专项另有 75 项通过，不计入下表。
一个 KB 编号对应一个测试函数；参数组合形成不同 pytest 节点。保留原编号，不重排。

| 模块 | 测试点 | 参数化节点 | 本轮结果 |
| --- | ---: | ---: | --- |
| 连接与兼容模式 | 8 | 18 | 18 通过 |
| 协议自解析与异步调度 | 26 | 104 | 104 通过 |
| 数据类型、OID 与 Codec | 33 | 84 | 84 通过 |
| 查询执行、事务与语句资源 | 41 | 203 | 203 通过 |
| 连接池 | 8 | 27 | 27 通过 |
| SQLAlchemy 异步方言 | 20 | 40 | 40 通过 |
| 用户认证与 MAC 信息上传 | 15 | 187 | 187 通过 |
| 合计 | 151 | 663 | 663 通过、0 预期失败、0 跳过、0 非预期失败 |

过程、函数、OUT 和多结果集归属查询执行模块；包身份归属连接模块。
性能与短时压力另计 7 场景、三模式 21 组，不与功能节点相加。
编号下细化 365 个设计场景，以 Rust 模板的“验证／验证条件”列明输入、操作和预期；不把设计场景数当测试函数数。
设计源为 [TEST_DESIGNS.json](TEST_DESIGNS.json)，Word 和 XMind 从同一清单同步。
场景按行为组织：共用的连接、认证、连接池和资源管理只列一次；占位符、专有类型、
编解码、方言和过程语法中有实际差异时才分模式。执行环境覆盖三模式不代表需求必须拆三份。
参照 Rust，只在具体需求或功能分支标注“（本次适配）”，单个测试点名称不重复标注。
实际修改项、修改路径回归、原有能力回归及场景限制在设计清单中区分。
COPY 是原有功能通道回归，不作为新增适配子系统；过程场景按模式列在查询执行模块。
存储过程、函数和多结果集属于场景调研与测试范围，不要求新增专项适配。
完整验证简单过程及函数 CALL 涉及的输入、OUT／IN OUT、函数返回内容，以及过程内多查询和输出参数组合；
SQL Server 提供的两个多语句样例分别执行并记录结果。不支持的场景说明实际行为与限制，
不以实现多结果集分组读取作为验收条件。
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

本轮两批执行中，活动 KB 节点分别为 615 项通过和 48 项通过，共 663 项。
评审专项另有 75 项通过。原始 JUnit 和日志位于 `review-20261215/`；已有截图保留原实测日期，当前统计见 CURRENT_SCOPE_RESULTS.json。
认证准备、依赖和恢复说明见 [认证 README](../../tests/kes/authentication/README.md)。
不启用专项时的默认跳过不能作为已完成证据。

### 需求列表与用例对应

下表将需求分解到最小可执行场景，并关联现有测试点和用例包。共同行为在三模式分别连接执行；仅数据库语法、类型或协议行为不同时拆分模式。结果集限制以当前驱动行为为准：行接口遇到多结果集抛出 `UnsupportedClientFeatureError`，不把合并后的行列表作为通过预期。

| 序号 | 验证内容 | 测试点与场景定位 |
| ---: | --- | --- |
| 1 | 连接参数是否生效 | KB-CONN-001/002 验证连接来源、目标地址和模式；KB-SA-004 通过 SQLAlchemy URL 验证缓存容量、TTL、命令执行超时及超时后连接恢复，并用本地握手无响应服务验证 `timeout` 生效。 |
| 2 | 自动识别、池连接重建与 Codec | KB-CONN-001、KB-POOL-005/013：省略 `kes_mode` 创建连接池，分别经事务归还、显式过期、查询数回收和空闲回收重建物理连接；核对 PID 变化、新连接自动识别的模式及对应 Codec 返回值。 |
| 3 | 连接池初始化被取消 | KB-POOL-007：先建立一个真实 KES 连接，再阻塞后续连接回调并取消初始化；确认任务传播 `CancelledError`、已建立连接关闭且对应服务端会话释放。三个模式分别执行。 |
| 4 | 自定义连接回调类型错误 | `test_pool_wrong_live_connection_type_is_closed_on_server`：三模式回调先返回真实错误子类连接，核对 `InterfaceError`、客户端关闭及服务端 PID 消失，再返回正确子类验证正常获取。KB-POOL-009/010另测 setup/reset 回调失败后的连接回收。 |
| 5 | Oracle 占位符大小写 | KB-PROTO-013/036：Oracle `:ID` 与 `:id` 各占绑定位置，重复相同大小写名称复用原位置；测试代码和预期以现行区分大小写语义为准。 |
| 6 | 非法参数数量的执行期行为 | KB-PROTO-010：预编译两参数 INSERT 成功后，分别执行 1、3、0 个参数；验证均抛 `InterfaceError`、表数据不变，并在错误后继续执行预编译查询和 `SELECT 987`。 |
| 7 | 占位符与参数方向组合 | KB-EXEC-020、KB-PROTO-036：三模式 IN／INOUT／OUT 调用中包含字符串、块注释和行注释伪占位符；MySQL 使用 `CALL proc(?, ?, ?) # 返回写入 $9`，确认注释中的 `$9` 不参与参数数量或方向校验，实际调用仍返回预期 OUT 值。 |
| 8 | 空、异构结果集边界 | KB-EXEC-028/052/057 与 `test_routine_result_set_boundaries`：MySQL、Oracle、SQL Server 分别使用本模式过程语法验证首个、中间、末尾、全部空结果集及不同列数、不同类型，共六类边界；直接和预编译行接口均抛 `UnsupportedClientFeatureError`，不合并业务行，异常后连接可用。KB-EXEC-056另测 OUT 组合；当前不提供 `nextset()`。 |
| 9 | SQLAlchemy 与驱动双层缓存 | KB-SA-010：先重复执行同一语句建立 SQLAlchemy prepared-statement cache 与驱动语句缓存，`DEALLOCATE ALL` 后直接重执行原 SQL；核对两层旧语句均失效/关闭，新语句重新准备且结果正确。 |
| 10 | DEALLOCATE 注释与多语句 | KB-EXEC-016验证原生简单查询协议下尾注释、前置注释、关键字间注释及释放后接查询，直接重执行原缓存 SQL 后自动重建。KB-SA-010验证 SQLAlchemy 带注释释放时双层失效；释放加查询批次在扩展协议准备阶段抛 `ProgrammingError`，命令未执行，两层缓存保持有效，回滚后可继续查询。 |
| 11 | 转换 SQL 相同的语句缓存回收 | KB-EXEC-014、评审回归 `test_rewritten_cache_eviction_closes_old_server_statement`：不同占位符写法转换为同一 SQL 后触发淘汰，核对旧服务端语句释放、当前对象不被误关且可继续执行。 |
| 12 | 返回类型而不只返回值 | KB-TYPE-004～042：结果断言同时检查值与 Python 类型；模式特有类型按 MySQL、Oracle、SQL Server 分别执行，含 NULL、零值和边界值。 |
| 13 | SQL Server Codec 重置 | KB-TYPE-042：对实际 sys 基础标量先注册自定义 Codec，验证返回自定义标记，再重置并核对默认 Python 类型和值；域及复合类型分别验证其默认重置，不向不支持文本 Codec 的类型注册。 |
| 14 | 原生驱动与 ORM 类型对照 | Decimal、MySQL TIME、SQL Server BIT/UUID 用例均做原生写入/SQLAlchemy 读取和反向读写，核对值与 Python 类型；同时检查数据库实际列类型，区分服务端类型表示与方言重复转换。 |
| 15 | Decimal 精度路径 | `test_sqlalchemy_high_precision_numeric_round_trip`：三模式验证 NUMERIC(18,2) 的 1000000000000000.01、(20,4) 的 12345678901234.1251、(20,18) 的 0.1234567890123456 及 (38,18) 大数；覆盖插入、更新、批量、双向读写和反射精度，逐位比较 Decimal。 |
| 16 | MySQL SQLAlchemy TIME | `test_mysql_time_processor_preserves_decoded_duration`、`test_sqlalchemy_native_time_and_uuid_round_trip`：双向读写普通时间、超过 24 小时、负时间、微秒、零值/NULL，检查绑定值、返回值和值类型。 |
| 17 | SQL Server SQLAlchemy 特殊类型 | SQLAlchemy 类型用例：覆盖 BIT 与 UNIQUEIDENTIFIER 的 Python 参数绑定、结果值和类型；UUID 分别验证 `uuid.UUID` 与字符串配置。 |
| 18 | 事务启动失败后的状态清理 | KB-EXEC-042 与 `test_transaction_start_failure_recovers_on_live_connection`：三模式由真实服务端拒绝 BEGIN，确认 `_top_xact` 清空，再验证后续事务提交保留数据、回滚撤销数据。 |
| 19 | SQL Server 批量事务取消与超时 | 三种批量 API 分别验证事务内外执行中的超时/取消，事务准备未发送及已发送的中断、提交/释放保存点前超时、恢复超时。失败批次回滚，外层原数据保留；可恢复时连接复用，恢复超时则终止连接并保留原异常。 |
| 20 | 并发事务数据正确性 | PERF-007：除核对成功提交总数外，逐行核对主键、文本、Decimal 及提交/回滚标记，确认无重复、缺失或错误关联数据。 |
| 21 | SQLAlchemy 方言加载预期 | SQLAlchemy 方言用例：固定方言类不因物理连接模式初始化而被运行时改类；已注册事件/扩展在初始化前后均执行，异模式连接被拒绝并关闭。 |
| 22 | 自动方言识别、重连及多主机回退 | KB-SA-009：在三种模式分别通过 `pool_pre_ping` 终止旧物理连接并重建，核对 PID、驱动模式、Engine 方言模式和 DATE Codec；再配置首地址不可达、第二地址为当前模式的有效节点，验证回退后方言及 Codec 一致。当前场景验证不可达节点回退，不代表跨模式主备切换；异模式连接仍按现有模式一致性用例验证拒绝。 |
| 23 | Oracle 同名表跨 Schema | KB-SA-017 与 `test_oracle_explicit_schema_prevents_shadow_table_writes`：两个 Schema 建同名表并写入不同标记，显式 Schema 的查询/更新/删除只影响目标表。 |
| 24 | Oracle 元数据表达式完整性 | `test_oracle_reflected_default_preserves_double_colon_literal` 实库验证 `'A::B'` 默认值、`lower('NEW::STATUS')` 函数默认值及 `status <> 'old::status'` 检查约束，核对反射定义及实际插入结果；词法单元另覆盖标识符、q 引号、转换及括号。 |
| 25 | 多项适配组合业务流 | `tests/review/test_review_regressions.py::test_combined_mode_detection_types_transactions_and_statement_cache`：三模式同一业务流串联模式识别、类型读写、事务提交/回滚及语句缓存释放；逐步核对数据、Python 类型、事务状态和连接复用。SQLAlchemy 组合行为由独立方言用例验证，不混称为该驱动层组合用例。 |

专项回归代码位于 `tests/review/test_review_regressions.py`；KES 集成用例通过 `tests/kes/support/config.py` 连接三个模式实例。测试编号、用例包和场景预期同步维护在 `TEST_CASE_INDEX.md`、`TEST_DESIGNS.json`。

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

逐次校验返回值，记录吞吐、P50/P95/P99 和错误；事务最终行数等于成功提交数，
并将每行主键、任务/序号文本、Decimal 金额与预期逐一比较，检查无错写或回滚残留。
验证池占满后的超时恢复，关闭后检查会话、测试表及客户端资源。
2026-12-15 三模式 21 组完成，1,642,948 次操作、0 错误，事务内容与清理核对通过。
未约定绝对速度门槛；120 秒短压不替代 24 小时长稳，不推定生产容量或无泄漏。
步骤和结果见 [性能说明](PERFORMANCE_TESTING.md)、[实测结果](PERFORMANCE_RESULTS.md)。

## 7. 判定与限制

返回值、Python 类型、异常、数据库状态及资源状态断言须满足，不能用无报错
代替核对，也不能为通过而跳过 codec 或类型错误。
当前单结果行接口遇到多个结果集时抛出 `UnsupportedClientFeatureError`。
OUT/INOUT 与多结果集组合的三模式、缓存 0／100 共 6 项均通过限制断言：
首次、重复及 NULL 输入调用均明确拒绝，业务行不被合并，错误后连接可继续使用。
这些测试通过表示限制行为符合预期，不表示支持分组读取多结果集。旧版协议错误记录保留在历史执行目录。
此处的验收内容是场景覆盖、实际结果及限制说明；未新增过程或多结果集接口不列为待完成适配项。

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

[本轮证据](../_static/kes-testing/review-20261215/)包含两批原始 JUnit、
663 个活动 KB 执行结果、75 项评审专项和完整执行日志；151 个点清单见 case_manifest.json，
源码摘要见 CURRENT_SCOPE_RESULTS.json。此前部署截图保留原日期。
原生 PostgreSQL 对照 XML 和逐项结果位于
`../_static/kes-testing/pg-upstream-20261210/native/`。本轮性能证据为
`docs/_static/kes-testing/review-20261215/performance.json`，历史性能记录独立保留。

```bash
python3 -m pip install -r tools/requirements-test-docs.txt
PYTHONPATH=. python3 tools/apply_kes_test_review.py
```

同步工具修改现有 Word 正文，不重新设计布局；XMind 使用已评审 Rust 模板的主题及左右布局。
右侧为测试方案设计，左侧为测试环境和需求分析；需求分析按模板保留原始需求、
需求分解表、关联功能分析、使用约束、需求列表与用例对应及测试重点分析。
工具读取历史执行记录，仅允许在 CASE_SCOPE_REDUCTION.json 明确登记的退役节点退出
现行统计；未知节点、重复节点及缺失结果仍报错。原始执行证据不因方案整理而改写。
