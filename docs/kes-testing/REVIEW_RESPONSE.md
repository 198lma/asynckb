# 测试评审逐项处理记录

三模式功能回归和文档同步日期：2026-12-15。已同步仓库中的 Word、XMind 和报告。
本轮实际重跑三模式及活动认证测试；原生 PostgreSQL 对照保留 2026-12-10 的记录。
原文档备份在下载目录 `asynckb-评审修改前备份-*` 中。

范围确认：存储过程、函数及多结果集要求调研场景、完整测试并说明结果，不要求专项适配。
基础 CALL 的 IN／OUT／IN OUT、函数返回、过程内多查询及输出参数组合均列入测试；
SQL Server 提供的两个样例分别验证。当前不支持分组读取属于测试结论，不是未完成的适配任务。

| 评审意见 | 修改位置与处理 | 验证状态 |
| --- | --- | --- |
| 去除旗帜，保留需求到测试点映射 | XMind 递归清除 markers；保留需求分析/测试环境/测试方案设计；用例包为实际 .py 文件名 | 自动检查无旗帜、七模块及 151 个编号 |
| 增加 Windows 驱动端平台 | Word 4.4、XMind 平台分支、WINDOWS_TESTING.md、kes-windows.yml；明确 MSVC、Proactor、远程三模式 | 已按客户端平台列出环境、范围和执行入口 |
| 占位符错误/边界/注释 | KB-PROTO-001/004/009/036；加入原文 `CALL demo(?, ?) # 返回写入 $9\n`、32767/32768、前导零、引号及嵌套注释 | 本轮单元和三模式集成通过 |
| 拆分最小场景，明确表达式和多语句 | 151 个 KB 函数下细化 365 个设计场景；001 仅内部签名识别，037 实际数据库执行；按 Rust 的验证/验证条件列出输入、操作和预期 | 代码编号、设计清单、Word、XMind 自动对照 |
| 按模式区分语法/类型/过程 | TYPE 模式矩阵逐类型列值；EXEC 中分别列 MySQL/Oracle/SQL Server CALL、函数、多查询和限制 | 本轮按各模式真实预期执行，不统一套 PG 断言 |
| 区分需求修改和原有功能 | 在需求或功能分支标“（本次适配）”，原有能力和场景限制分别说明；COPY 基础路径为回归，不列新增子系统 | Word 3.4、详细点；XMind 对应分类；原生对照映射 |
| 报告缺部署和执行截图 | 报告原“测试框架部署与执行”位置插入 wheel 构建/隔离安装导入、pytest 及隔离认证日志浏览截图 | 截图由实际保存日志生成浏览页面后截取，非终端现场截图；原始 .log/.xml 同存，可核对 |
| 非适配 kes_mode 和 KES PG 模式 | KB-CONN-005/011 验证非法参数拒绝和模式归一化；PG-CONN-001/002 在独立 test_kes_pg_mode.py 中验证 KES PG 自动识别、参数查询、关闭及三种显式错误模式的会话清理 | Word 3.4、5.1.1 与 XMind 需求映射、独立用例包对应；PG 连接用例不计入三模式历史实测统计 |
| 具名绑定与参数名大小写 | KB-PROTO-002/013/036；Oracle :Name/:name 与 SQL Server @Name/@name 均分别绑定；真实查询均返回 16 | 通过；具名 token 改写后仍按位置传 args，不增加字典绑定 API |
| 三模式过程内多查询及 ZIP 原场景 | EXEC-028 Oracle RETURN_RESULT，030 SQL Server 嵌套，057 MySQL 嵌套；049～052 原始 ZIP 双 SELECT 与 NOCOUNT DML | 行接口明确拒绝多结果集，不合并行，错误后连接可复用；056 OUT 组合 6 项限制验证通过；execute 命令状态和 NOCOUNT DML 数据核对通过 |
| 原生用例说明及未通过项 | Word 7.5 和 XMind“非需求模块”单列“上游原生用例（原有功能回归）”；列用例包、验证、验证条件和实测记录；原生 PostgreSQL 逐项结果及证据见 NATIVE_POSTGRESQL_REGRESSION.md | 2026-12-10 在同一 PostgreSQL 14.25 实例对照运行 asyncpg 0.31.0 与 asynckb 0.31.0.post12；两边均 308 项通过、4 项跳过、0 项失败，643 个 subTest 通过，逐项差异为 0。旧 UPSTREAM_REGRESSION.md 中的 77/80/62 是 KES 三模式差异调查，不是原生 PostgreSQL 回归结果 |

## 本轮实际执行

- KES 三模式实例活动 KB 节点：615 通过；隔离认证/MAC：48 通过。
- 合计 663 通过、0 预期失败、0 跳过、0 非预期失败；评审专项另有 75 项通过，合计 738 项，编号追溯和文档检查另计。
- 原生 PostgreSQL 回归结果已更新为两边逐项一致通过；4 项跳过分别为 3 个依赖未安装 k5test 的 Kerberos 用例和 1 个仅适用于 Windows 的 SSPI 用例。KES 模式差异调查中的失败数单独保留，不作为原生 PostgreSQL 回归结论。
- 历史 wheel 构建、独立安装和原生 PostgreSQL 记录保留各自执行日期。
- 本轮性能/短压 21 组通过，1,642,948 次操作、0 错误；三模式逐行数据、回滚、连接池恢复与清理检查通过，原始指标见 review-20261215/performance.json。

## 保存点缺陷修复

已修复 SQL Server 大批量输入迭代器异常被保存点错误覆盖的问题。
根因是该模式回滚到保存点后移除目标保存点，驱动重复释放导致二次错误。
当前实现已将 SQL Server 批量事务及保存点控制移至 `asynckb/connection.py`，
协议层负责收发与取消；异常路径回滚后不重复释放已移除的保存点，成功路径保留释放。
KB-EXEC-034 扩展为 12 个组合，先复现失败再验证通过，核对同一原始异常对象、批次整体回滚、
外层此前写入保留及最终提交／回滚。原生部分写入断言与 KES 批次原子性不同，历史记录不改写。
本次已修改驱动生产源码并重新编译，没有向 GitHub 推送。

## 按原意见逐条回复

### 测试方案文档

1. 已去除 XMind 旗帜，使用 Rust 已评审文件的主题和左右布局：右侧测试方案设计，左侧测试环境和需求分析。需求分析包含原始需求、需求分解表、关联功能分析、使用约束、需求列表与用例对应、测试重点分析，保留需求点到 KB 测试编号的对应关系。
2. 已按 Rust 模板将 Windows x64 列入驱动客户端测试环境，写明 CPython、MSVC、Proactor、远程三模式及可移植测试范围，并提供执行命令和工作流。
3. 已补占位符编号上限、非法编号、名称大小写、引号和注释保护。原例 `CALL demo(?, ?) # 返回写入 $9\n` 已加入，改写为两个绑定位置，注释中的 `$9` 保持原样，不计入参数。此例验证 SQL 识别和改写，不以解析测试冒充过程实际调用。
4. 现行 151 个测试点细化为 365 个设计场景，以验证/验证条件说明输入、操作、预期。KB-PROTO-001 负责内部 CALL/EXEC 签名及绑定位置识别；实际过程调用在 KB-PROTO-011/012 和 KB-EXEC-020 等验证，表达式及多语句在 KB-PROTO-037 验证。带参数双 SELECT 在 SQL Server 下由单结果行接口抛出 UnsupportedClientFeatureError，在 MySQL/Oracle 报 42601；错误后连接均可继续使用。SQL Server 命名形式 `EXEC proc @formal=@input` 等受限写法也单独列明。
5. Word 和 XMind 仅在占位符、专有类型、编解码、方言及过程语法存在差异时分模式列明输入输出和预期；连接、认证、连接池及其他行为一致的场景合并列出，不因在三模式执行而重复拆分。代码沿用函数式 pytest：专有类型和语法使用独立的 mysql/oracle/sqlserver 测试函数及 fixture，共用场景按模式参数化。
6. 已标注适配修改项、修改路径回归、原有能力回归、场景限制验证。COPY 基础能力作为原有通道回归，不列为新增适配能力；已增加原生用例与修改路径的对应说明。

### 测试报告文档

1. 保留模板原有部署与执行步骤及实际日志浏览截图，字体、样式与页面设置保持；截图保留原日期，本轮实际结果写入正文并关联新的 JUnit，避免把历史截图当成本轮现场截图。

### 测试用例

1. 已补自动识别、DSN/显式参数优先级、非法 kes_mode 拒绝，以及服务端 PG 模式检测结果归一化。KES PG 实际连接场景另列 PG-CONN-001/002，测试代码和 Word、XMind 的用例包、验证条件及预期结果一一对应；不与三模式历史实测统计混算。
2. 已补编号边界、重复具名参数和大小写。Oracle `:Name/:name` 和 SQL Server `@Name/@name` 均分别绑定，实际查询均返回 16；仅完全同名标记复用。调用 API 仍按位置传参，不新增字典式参数绑定接口。
3. 已补三模式过程内部多查询：MySQL 嵌套过程、Oracle RETURN_RESULT/REF CURSOR、SQL Server 嵌套 CALL/EXEC，以及 SQL Server ZIP 原双 SELECT 与 NOCOUNT DML。单结果行接口遇到多个结果集时明确拒绝，错误后连接可继续使用；execute 返回命令状态，DML 场景核对表数据。OUT/INOUT 与多组查询组合的 6 项限制验证通过，不计为支持能力。独立 REF CURSOR 在事务内按游标读取验证。
4. 已在同一原生 PostgreSQL 14.25 实例对照运行原版 asyncpg 与 asynckb 的 22 个上游运行时测试文件，仅调整测试副本的导入名及明确包含包模块名的对象名称断言，SQL、数据和功能断言不变。两边均为 308 项通过、4 项跳过、0 项失败，逐项差异为 0；跳过原因为 Kerberos 依赖和 Windows 专用条件。此前在 KES 三模式运行七个上游文件的差异调查独立保留，不作为原生 PostgreSQL 回归结论。SQL Server 保存点缺陷已修复，KB-EXEC-034 的 12 项回归通过。

## 正文与对应关系复核

清除报告执行结果中重复插入的原生回归段落；已修复的保存点缺陷移到修复验证说明，
不再列为遗留缺陷。当前 KB 执行共 663 项，评审专项 75 项，全部通过；旧版完整执行记录独立保留，
性能 21 组、原生 PostgreSQL 回归及 KES PG 连接用例分别管理。
XMind 的 KES PG 用例归属独立的 test_kes_pg_mode.py，正常与错误场景分开组织。
同步工具重复执行不会叠加正文、用例包或需求对应表。封面和修订表保留原内容，由文档负责人维护。

## 按 Rust 模板精简与标注

需求分解和类型/方言功能分支标注“（本次适配）”，不在每个 KB 测试点名称后标注。
删除 12 个与上游原生回归重复的通用测试；保留 151 点、365 个设计场景、663 个 KB 执行节点；本轮实际重跑为 663 项通过。
原始 696 项历史执行证据单独保留。
删减编号、原因和上游文件见 CASE_SCOPE_REDUCTION.json。
上游原生用例按 Rust 的“验证—验证条件—实测记录”层级列出：两套驱动均 308 通过、
4 跳过、0 失败；没有新增失败或逐项差异，跳过原因保留说明。

## 2026-12-13 代码适配意见处理

1. 刷新仓库手册、修改说明、测试方案和报告正文，清除代码修改说明 Word 正文中的 Markdown 标记，保留现有段落和字体格式；同步 XMind 受影响的用例预期。
2. 修正 Oracle 具名占位符键的大小写折叠；`:ID`、`:id` 分别编号，完全同名时复用。先以失败测试复现，再通过单元和真实 Oracle 查询验证；注释、保留编号和其他模式行为一并回归。
3. SQLAlchemy 实现迁至 `asynckb/dialects/sqlalchemy.py`，更新注册入口、测试及手册。方言随同一个发行包发布，SQLAlchemy 保持可选依赖；基础驱动不依赖其导入。原 `asynckb.sa_dialect` 保留兼容转发，URL 仍为 `kingbase+asynckb://`。
4. 多结果集没有新增接口。当前 `fetch()`、`fetchrow()`、`fetchval()` 等单结果行接口遇到多个结果集会抛出 `UnsupportedClientFeatureError`，不把不同查询的业务行合并返回；错误后连接可继续使用。空结果集边界和 `nextset()` 仍不支持。OUT／IN OUT 与多结果集组合的当前预期按同一拒绝行为验证；2026-12-13 记录的 6 个 `ProtocolError` 属于旧实现的历史结果，不作为当前通过预期。

本轮证据：`docs/_static/kes-testing/review-20261215/`。功能及认证合计 663 项通过、0 预期失败、0 跳过、0 非预期失败；评审专项另有 75 项通过。原生 PostgreSQL 对照保留原执行日期。

## 二十五项预审意见对应

以下为本轮补齐后的代码、验证及方案对应。详细输入、操作和预期统一维护于 TEST_DESIGNS.json，并同步到 Word 和 XMind，避免在需求映射中重复整段场景。

| 序号 | 意见与处理结果 | 对应测试 |
| ---: | --- | --- |
| 1 | 实际触发连接/命令超时；容量淘汰及 TTL 到期后直接检查缓存，错误后恢复查询 | KB-SA-004 |
| 2 | 自动识别创建池；过期、查询数、空闲回收后检查新 PID、模式及 Codec | KB-POOL-005/013 |
| 3 | 已建立一条真实连接后取消池初始化，检查客户端关闭和服务端会话消失 | KB-POOL-007 |
| 4 | 返回错误子类的真实连接，检查 InterfaceError、关闭及服务端清理，再获取正确连接 | KB-POOL-007；test_pool_wrong_live_connection_type_is_closed_on_server |
| 5 | Oracle 名称区分大小写；完全相同名称复用绑定位置 | KB-PROTO-013/036 |
| 6 | 预编译成功后传多、少、零参数，核对 InterfaceError、无数据变更、连接可用 | KB-PROTO-010 |
| 7 | 三模式调用绑定方向与注释组合；MySQL # 注释中的 $9 不计入参数 | KB-EXEC-020；KB-PROTO-036 |
| 8 | 三模式各测首个/中间/末尾/全部空集及异构列数/类型；行接口明确拒绝多结果集并可恢复，未实现 nextset() | KB-EXEC-028/052/057；test_routine_result_set_boundaries |
| 9 | 先填充两层缓存，释放后检查旧对象关闭/清空及新对象身份，直接重执行原 SQL | KB-SA-010 |
| 10 | 原生简单协议验证注释/多语句释放并自动重建；SQLAlchemy 扩展协议拒绝多语句时检查缓存未误清理 | KB-EXEC-016；KB-SA-010 |
| 11 | 两种写法转换为同一 SQL，容量 1 触发淘汰，核对客户端旧对象及服务端语句释放 | KB-EXEC-014；test_rewritten_cache_eviction_closes_old_server_statement |
| 12 | 核对值、Python 类型及服务端实际类型；区分 bool/int、Decimal/float 等 | KB-TYPE-004～042；各模式类型矩阵 |
| 13 | 对实际 sys 基础标量注册自定义 Codec，先检查标记，再重置并检查默认值和类型；域/复合类型单列默认重置 | KB-TYPE-042 |
| 14 | 原生写/ORM 读及反向读写；核对 Decimal、TIME、BIT/UUID 的数据与类型 | KB-SA-013/014/015；评审类型集成用例 |
| 15 | 四种 NUMERIC 精度逐位比对，包含指定的三个易丢失精度示例；插入、更新、批量及反射 | test_sqlalchemy_high_precision_numeric_round_trip |
| 16 | MySQL TIME 普通、零、超过24小时、负值、微秒、NULL 双向读写 | test_sqlalchemy_native_time_and_uuid_round_trip |
| 17 | SQL Server BIT 的 bool 绑定与结果类型、UUID 原生对象及字符串配置；修复 BIT 被转为 int 的实库缺陷 | test_sqlalchemy_sqlserver_bit_and_uuid_bind_result_types |
| 18 | 三模式服务端拒绝 BEGIN 后检查 _top_xact 清空，后续提交和回滚数据正确 | test_transaction_start_failure_recovers_on_live_connection |
| 19 | 批量 API 事务内外执行超时/取消、准备中断、收尾及恢复超时；修复未发送 SAVEPOINT 就回滚导致外层事务失效的问题 | KB-EXEC-034；批量专项 |
| 20 | 每行编码任务及序号，金额随行变化，最终逐行比较主键、文本、Decimal，检查无回滚残留 | PERF-007 |
| 21 | 方言入口为 asynckb.dialects.sqlalchemy；引擎固定类，旧入口只作兼容转发 | KB-CONN-009；包身份回归 |
| 22 | 三模式 pre-ping 重建、不可达首地址回退；循环组合异模式连接，检查拒绝、关闭及原连接仍可用 | KB-SA-009；test_engine_keeps_dialect_identity_and_rejects_mode_changes |
| 23 | 两个 Schema 同名表带不同标记，显式 Schema CRUD 仅改变目标数据 | KB-SA-017；test_oracle_explicit_schema_prevents_shadow_table_writes |
| 24 | Oracle 默认值 'A::B'、函数默认值及含 old::status 的约束；反射完整性和实际默认值插入 | test_oracle_reflected_default_preserves_double_colon_literal |
| 25 | 模式识别、专有类型、提交/回滚、驱动和 ORM 缓存组合业务流；其他组合见对应过程、池和批量用例 | test_combined_mode_detection_types_transactions_and_statement_cache |
