# KES 模式上游用例差异调查

实测日期：2026-12-08。这份记录是在 KES MySQL、Oracle、SQL Server 模式运行 PostgreSQL 上游用例所得的差异调查，不是原生 PostgreSQL 回归结果。原有功能回归应查看 [NATIVE_POSTGRESQL_REGRESSION.md](NATIVE_POSTGRESQL_REGRESSION.md)：两套驱动在原生 PostgreSQL 上均为 308 项通过、4 项跳过、0 项失败，逐项差异为 0。

## 方法

通过 tools/run_upstream_regression.py 运行原版的 execute、prepare、transaction、record、types、utils、exceptions 七个测试文件。
只替换 Python 导入路径为 asynckb；SQL、断言和预期字符串不改动。每模式新建独立业务数据库，执行后删除。
原文件及执行副本 SHA256 见 source-provenance.json；原始 SQL 和断言可按上游文件名、类名、函数名定位。

## KES 模式执行结果

| 模式 | JUnit 记录（含 subTest） | 通过记录 | 失败记录 | 错误记录 |
| --- | ---: | ---: | ---: | ---: |
| mysql | 92 | 77 | 15 | 0 |
| oracle | 92 | 80 | 12 | 0 |
| sqlserver | 93 | 62 | 30 | 1 |

JUnit 包含 unittest subTest 记录，不能把上述记录数当成独立测试函数数；同一函数的运行和清理错误也可能分别记录。
终端 pytest 汇总保存在各模式 .log，失败用例没有删除、跳过或改成预期通过。

## 差异与待处理问题

- 上游固定英文错误文案，而当前实例返回中文；对应错误类型可一致，但原文案断言失败。
- 上游对 Record、Transaction 的模块名/repr 固定为 asyncpg；独立包更名后字符串断言不同。
- MySQL／SQL Server 的 DECIMAL 默认小数位、除零及 DDL 事务语义，和 PostgreSQL 预期不同；不能修改 codec 去伪造 PG 返回。
- EXPLAIN JSON 的目录实体/计划节点、SQL Server PG 数组写法、TIMESTAMP 类型、SQL PREPARE/EXECUTE 和手写 BEGIN 语法存在差异。
- SQL Server 外层事务内的大批量迭代器异常曾被保存点清理错误覆盖，已修复：ROLLBACK TO 已移除目标保存点，不再重复 RELEASE。KB-EXEC-034 的三种 API、两种事务入口及两类异常共 12 项通过，原异常、批次原子性和外层事务提交／回滚均验证。原生该用例要求保留部分批次写入，与 KES 批次整体回滚的约定不同，不能把原生原断言记为通过。初次失败原始记录保留。
- 部分 DuplicateTableError 是前序原生用例失败后未完成清理引起的连带失败，不可视为多个独立驱动缺陷，也不可把它们改写成通过。

本调查未在 KES 模式执行完整 PostgreSQL 上游套件；完整连接集群管理、全部 codec/COPY/cursor/pool、故障注入、子解释器及专用 PostgreSQL 扩展测试均未纳入。原生 PostgreSQL 上运行的上游测试对照已于 2026-12-10 单独完成，具体范围和逐项证据见 [NATIVE_POSTGRESQL_REGRESSION.md](NATIVE_POSTGRESQL_REGRESSION.md)。

## 修改项与原有行为映射

| 变化/行为 | KES 用例 | 上游测试参考位置 |
| --- | --- | --- |
| 独立发行名称 | KB-CONN-008～010 | test_record.py、test_transaction.py 中名称/repr 断言 |
| 占位符和参数方向 | KB-PROTO-001～014、036～037；KB-EXEC-020～027、053～054 | 上游没有 KES 原生占位符/输出方向接口；标准 $n 执行见 test_execute.py、test_prepare.py |
| 动态 OID 与专有 Codec | KB-TYPE 系列 | test_types.py 验证 Range API；本轮未原样执行完整 test_codecs.py |
| 预编译首行、状态与语句资源 | KB-EXEC-004、010、013～016、035～036 | test_prepare.py |
| 批量原子性与事务恢复 | KB-EXEC-007～008、032、034、042～047 | test_execute.py、test_transaction.py；大批量迭代器风险见下表 |
| COPY 原有通道 | 保留 KB-PROTO-021～022、025～032 等路径及异常恢复回归；原 KB-PROTO-020、024 通用基础用例已删除 | 通用基础流程归入原生 PostgreSQL 的 test_copy.py 回归，见 NATIVE_POSTGRESQL_REGRESSION.md；不作为新 COPY 子系统验收 |
| 原有连接池/认证 | KB-POOL；KB-AUTH 标准认证部分 | 上游全量 test_pool.py/test_connect.py 未原样运行；KES 场景独立验证 |
| SQLAlchemy KES 方言 | KB-SA 系列 | 新增适配，上游无相同 KES 方言用例 |

## 未通过记录逐项定位

| 模式 | 上游文件/类/函数 | 结果 | 首要错误 |
| --- | --- | --- | --- |
| mysql | `test_exceptions.TestExceptions::test_exceptions_str` | failed | AssertionError: '函数的最后语句必须是 SELECT 或 INSERT/UPDATE/DELETE RETURNING.' != "Function's final statement must be SELECT or INSERT/UPDATE/DELETE RETURNING." |
| mysql | `test_execute.TestExecuteScript::test_execute_exceptions_1` | failed | AssertionError: "relation "__dne__" does not exist" does not match "关系 "__dne__" 不存在" |
| mysql | `test_execute.TestExecuteScript::test_execute_script_3` | failed | AssertionError: "cannot insert multiple commands" does not match "无法插入多条命令到一个准备好的语句中" |
| mysql | `test_execute.TestExecuteScript::test_execute_script_check_transactionality` | failed | AssertionError: PostgresError not raised |
| mysql | `test_prepare.TestPrepare::test_prepare_02` | failed | AssertionError: "column "a" does not exist" does not match "字段 "a" 不存在" |
| mysql | `test_prepare.TestPrepare::test_prepare_03` | failed | AssertionError: Decimal('124') != 123.5 |
| mysql | `test_prepare.TestPrepare::test_prepare_14_explain` | failed | AssertionError: '_typ' != 'pg_type' |
| mysql | `test_prepare.TestPrepare::test_prepare_16_command_result` | failed | asynckb.exceptions.DuplicateTableError: 关系 "mytab" 已经存在 |
| mysql | `test_prepare.TestPrepare::test_prepare_21_errors` | failed | AssertionError: DivisionByZeroError not raised |
| mysql | `test_record.TestRecord::test_record_no_new` | failed | AssertionError: "cannot create 'asyncpg.protocol.record.Record' instances" does not match "cannot create 'asynckb.protocol.record.Record' instances" |
| mysql | `test_record.TestRecord::test_record_subclass_06` | failed | AssertionError: "record_class is expected to be a subclass of asyncpg.Record" does not match "record_class is expected to be a subclass of asynckb.Record, got <class 'test_record.TestRecord.test_record_subclass_06.<locals>.MyRecordBad'>" |
| mysql | `test_record.TestRecord::test_record_values` | failed | AssertionError: False is not true |
| mysql | `test_transaction.TestTransaction::test_transaction_interface_errors` | failed | AssertionError: False is not true |
| mysql | `test_transaction.TestTransaction::test_transaction_nested` | failed | AssertionError: ""mytab" does not exist" does not match "关系 "mytab" 不存在" |
| mysql | `test_transaction.TestTransaction::test_transaction_regular` | failed | AssertionError: ""mytab" does not exist" does not match "关系 "mytab" 不存在" |
| oracle | `test_exceptions.TestExceptions::test_exceptions_str` | failed | AssertionError: '函数的最后语句必须是 SELECT 或 INSERT/UPDATE/DELETE RETURNING.' != "Function's final statement must be SELECT or INSERT/UPDATE/DELETE RETURNING." |
| oracle | `test_execute.TestExecuteScript::test_execute_exceptions_1` | failed | AssertionError: "relation "__dne__" does not exist" does not match "关系 "__dne__" 不存在" |
| oracle | `test_execute.TestExecuteScript::test_execute_script_3` | failed | AssertionError: "cannot insert multiple commands" does not match "无法插入多条命令到一个准备好的语句中" |
| oracle | `test_execute.TestExecuteScript::test_execute_script_check_transactionality` | failed | AssertionError: ""mytab" does not exist" does not match "关系 "mytab" 不存在" |
| oracle | `test_prepare.TestPrepare::test_prepare_02` | failed | AssertionError: "column "a" does not exist" does not match "字段 "a" 不存在" |
| oracle | `test_prepare.TestPrepare::test_prepare_14_explain` | failed | AssertionError: '_typ' != 'pg_type' |
| oracle | `test_record.TestRecord::test_record_no_new` | failed | AssertionError: "cannot create 'asyncpg.protocol.record.Record' instances" does not match "cannot create 'asynckb.protocol.record.Record' instances" |
| oracle | `test_record.TestRecord::test_record_subclass_06` | failed | AssertionError: "record_class is expected to be a subclass of asyncpg.Record" does not match "record_class is expected to be a subclass of asynckb.Record, got <class 'test_record.TestRecord.test_record_subclass_06.<locals>.MyRecordBad'>" |
| oracle | `test_record.TestRecord::test_record_values` | failed | AssertionError: False is not true |
| oracle | `test_transaction.TestTransaction::test_transaction_interface_errors` | failed | AssertionError: False is not true |
| oracle | `test_transaction.TestTransaction::test_transaction_nested` | failed | AssertionError: ""mytab" does not exist" does not match "关系 "mytab" 不存在" |
| oracle | `test_transaction.TestTransaction::test_transaction_regular` | failed | AssertionError: ""mytab" does not exist" does not match "关系 "mytab" 不存在" |
| sqlserver | `test_exceptions.TestExceptions::test_exceptions_str` | failed | AssertionError: '函数的最后语句必须是 SELECT 或 INSERT/UPDATE/DELETE RETURNING.' != "Function's final statement must be SELECT or INSERT/UPDATE/DELETE RETURNING." |
| sqlserver | `test_execute.TestExecuteScript::test_execute_exceptions_1` | failed | AssertionError: "relation "__dne__" does not exist" does not match "关系 "__dne__" 不存在" |
| sqlserver | `test_execute.TestExecuteScript::test_execute_script_3` | failed | asynckb.exceptions.UndefinedTableError: 关系 "mytab" 不存在 |
| sqlserver | `test_execute.TestExecuteScript::test_execute_script_check_transactionality` | failed | AssertionError: PostgresError not raised |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_client_failure_in_transaction` | failed | asynckb.exceptions.InvalidSavepointSpecificationError: 保存点"__asynckb_batch_26__"不存在 |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_client_failure_in_transaction` | error | failed on teardown with "asynckb.exceptions.InFailedSQLTransactionError: 当前事务被终止, 事务块结束之前的查询被忽略" |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_client_server_failure_conflict` | failed | asynckb.exceptions.DuplicateTableError: 关系 "exmany" 已经存在 |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_error_in_input_gen` | failed | asynckb.exceptions.DuplicateTableError: 关系 "exmany" 已经存在 |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_prepare` | failed | asynckb.exceptions.DuplicateTableError: 关系 "exmany" 已经存在 |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_returning` | failed | asynckb.exceptions.DuplicateTableError: 关系 "exmany" 已经存在 |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_server_failure` | failed | asynckb.exceptions.DuplicateTableError: 关系 "exmany" 已经存在 |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_server_failure_after_writes` | failed | asynckb.exceptions.DuplicateTableError: 关系 "exmany" 已经存在 |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_server_failure_during_writes` | failed | asynckb.exceptions.DuplicateTableError: 关系 "exmany" 已经存在 |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_timeout` | failed | asynckb.exceptions.DuplicateTableError: 关系 "exmany" 已经存在 |
| sqlserver | `test_execute.TestExecuteMany::test_executemany_timeout_flow_control` | failed | asynckb.exceptions.DuplicateTableError: 关系 "exmany" 已经存在 |
| sqlserver | `test_prepare.TestPrepare::test_prepare_02` | failed | AssertionError: "column "a" does not exist" does not match "字段 "a" 不存在" |
| sqlserver | `test_prepare.TestPrepare::test_prepare_03` | failed | AssertionError: Decimal('124') != 123.5 |
| sqlserver | `test_prepare.TestPrepare::test_prepare_04` | failed | AssertionError: 'SELECT 6' is not None |
| sqlserver | `test_prepare.TestPrepare::test_prepare_14_explain` | failed | KeyError: 'Relation Name' |
| sqlserver | `test_prepare.TestPrepare::test_prepare_16_command_result` | failed | asynckb.exceptions.DuplicateTableError: 关系 "mytab" 已经存在 |
| sqlserver | `test_prepare.TestPrepare::test_prepare_28_max_args` | failed | asynckb.exceptions.PostgresSyntaxError: 语法错误 在 "[$1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23,$24,$25,$26,$27,$28,$29,$30,$31,$32,$33,$34,$35,$36,$37,$38,$39,$40,$41,$42,$43,$44,$45,$46,$47,$48,$49,$50,$51,$52,$53,$54,$55,$56,$57,$58,$59,$60,$61,$62,$63,$64,$65, |
| sqlserver | `test_prepare.TestPrepare::test_prepare_explicitly_named` | failed | asynckb.exceptions.UndefinedFunctionError: 存储过程 foobar() 不存在 |
| sqlserver | `test_record.TestRecord::test_record_no_new` | failed | AssertionError: "cannot create 'asyncpg.protocol.record.Record' instances" does not match "cannot create 'asynckb.protocol.record.Record' instances" |
| sqlserver | `test_record.TestRecord::test_record_subclass_06` | failed | AssertionError: "record_class is expected to be a subclass of asyncpg.Record" does not match "record_class is expected to be a subclass of asynckb.Record, got <class 'test_record.TestRecord.test_record_subclass_06.<locals>.MyRecordBad'>" |
| sqlserver | `test_record.TestRecord::test_record_values` | failed | AssertionError: False is not true |
| sqlserver | `test_transaction.TestTransaction::test_transaction_interface_errors` | failed | AssertionError: False is not true |
| sqlserver | `test_transaction.TestTransaction::test_transaction_nested` | failed | AssertionError: ""mytab" does not exist" does not match "关系 "mytab" 不存在" |
| sqlserver | `test_transaction.TestTransaction::test_transaction_regular` | failed | AssertionError: ""mytab" does not exist" does not match "关系 "mytab" 不存在" |
| sqlserver | `test_transaction.TestTransaction::test_transaction_within_manual_transaction` | failed | asynckb.exceptions.PostgresSyntaxError: 语法错误 在输入的末尾 |
| sqlserver | `test_utils.TestUtils::test_mogrify_multiple` | failed | asynckb.exceptions.PostgresSyntaxError: 长度为0的分隔标示符 在 "[]" 或附近的 |
| sqlserver | `test_utils.TestUtils::test_mogrify_simple` | failed | asynckb.exceptions.DataError: invalid input for query argument $1: datetime.datetime(2016, 10, 10, 0, 0) (a bytes-like object is required, not 'datetime') |
