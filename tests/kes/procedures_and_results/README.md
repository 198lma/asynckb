# 查询执行：过程、函数与多结果场景

以下为 2026-12-15 回归验证的行为，属于查询执行模块。
本模块要求调研场景、完整测试现有接口并说明实际结果，不要求专项适配。
不新增完整存储过程子系统、`callproc()` 或 `nextset()`。
数据库负责定义和执行例程，驱动保留现有绑定、方向声明及查询接口。

## 按模式验证

| 模式 | 场景 | 本轮结果与边界 |
| --- | --- | --- |
| MySQL | IN/INOUT/OUT CALL、纯 OUT、NULL、重复和批量 | 通过；基础 CALL 为 `(7,'done')`，纯 OUT 为 `(42,None)`，缓存 0/100 均验证 |
| MySQL | SELECT/CALL 标量函数，默认与显式 IN | 输入 41、7、NULL 分别返回 42、8、None |
| MySQL | 嵌套过程内多条 SELECT、异构行、中间空查询 | 返回查询行的接口明确抛出 UnsupportedClientFeatureError，不合并不同结果集；异常后连接可继续使用 |
| Oracle | 自动方向和显式方向 CALL、纯 OUT、异常恢复 | 基础返回 `(7,'done')`、`(42,None)`，NULL、重复、批量通过 |
| Oracle | SELECT/CALL 标量函数 | 默认与显式 IN 返回预期标量 |
| Oracle | 匿名块 INSERT/UPDATE/DELETE RETURNING INTO | 3 项通过，同时核对输出值、操作后和回滚后表数据 |
| Oracle | 独立 INSERT RETURNING INTO | 当前实例报 42601，且未插入数据；普通 RETURNING 可执行，不能将匿名块通过写成独立 SQL 通过 |
| Oracle | DBMS_SQL.RETURN_RESULT 多查询、SYS_REFCURSOR | 多查询明确报不支持；单独返回 REF CURSOR 时仍可在事务内通过返回的 portal 执行 FETCH；不提供通用 nextset |
| SQL Server | CALL/EXEC 输入输出参数、纯 OUT | 通过；返回额外 `_retval_`，基础为 `(0,7,'done')`，纯 OUT 为 `(0,42,None)` |
| SQL Server | SELECT/CALL 标量函数 | SELECT 返回标量；CALL 的默认/显式 IN 和字面量均不返回函数行，应使用 SELECT |
| SQL Server | 嵌套 CALL/EXEC 中多条 SELECT | 返回查询行的接口明确报不支持；验证输入 7、9、NULL、直接/预编译及缓存 0/100，异常后连接可继续使用 |
| 三模式 | 同次返回 OUT/INOUT 和两组查询行 | 6 个组合均验证明确抛出 UnsupportedClientFeatureError，并核对 NULL、重复调用和后续普通查询；属于限制验证通过，不代表支持该组合 |

基础 CALL、Oracle 多查询/REF CURSOR 和 SQL Server 嵌套过程也在
`execution_transactions_statements/test_execution_transactions_statements.py`，
编号 KB-EXEC-020、023～030。此目录包含 KB-EXEC-049～057。
Word、XMind 对应点下分别列各模式输入、操作和预期，不按理论推测替代实测。

## SQL Server ZIP 原样测试

来源：`test_sqlserver_mul_sql.zip` 内 `test_sqlserver.md`；包内是说明和截图，
没有可直接执行的 Python 程序。归档 SHA256：
`5cf4796ceeb52f09da74a9d10d193c402b2a1c188cc5398e7e43338c79cadfce`。

| 编号 | 原始场景 | 结果 |
| --- | --- | --- |
| KB-EXEC-049 | `select 1; select 2;` 和 `select 1 select 2`；execute/fetch/prepare | 6 项通过。无绑定参数的 execute 返回 `SELECT 1`；fetch/prepare 明确报不支持，不合并结果行 |
| KB-EXEC-050 | 原始 `SET NOCOUNT ON/OFF` | 2 项通过，命令状态 `SET`，后续查询正常 |
| KB-EXEC-051 | 原始 `SET NOCOUNT ON/OFF` 下多 INSERT/UPDATE；分号/空格、字面量/绑定、三接口 | 24 项通过；最终表为 `[(1,'updated'),(2,'yy')]`，后续查询正常 |
| KB-EXEC-052 | 非空/空/非空三个查询 | 缓存 0/100 两项通过，明确报不支持，空结果集也不会被静默合并 |

共 34 个执行节点。原包截图对应旧环境，不能据其报错认定本次实例必然失败。
execute 的命令状态不是查询行，也不是每条语句受影响行数列表。

## 执行与证据

```bash
ASYNCKB_KES_PASSWORD='<测试密码>' python3 -m pytest \
  tests/kes/procedures_and_results \
  tests/kes/execution_transactions_statements \
  --kes-mode all -q --assert=rewrite --tb=short \
  -o junit_family=legacy --junitxml=procedure-results.xml
```

2026-12-15 三模式功能及认证回归为 663 项通过，另有 75 项评审专项通过，详见
`docs/_static/kes-testing/review-20261215/`。其中三模式均验证首个、中间、末尾、全部空结果集及不同列数、类型，
实际结果为行接口明确报不支持且连接可恢复；不把分组读取列为待完成适配项。
历史 2026-12-08 完整七模块记录为 690 通过、6 严格预期失败；当时清单精简后对应 652 通过、6 严格预期失败，无跳过。原始证据在
`docs/_static/kes-testing/regression-20261208/`。
另行原样对照上游七个测试文件仍有文案、更名及数据库语义差异。
SQL Server 大批量迭代器异常被保存点错误覆盖的问题已修复，KB-EXEC-034 的
12 项回归通过；该批次整体回滚，与原生用例保留部分写入的断言不同。
初次失败及修复后复测分别保留，详见 `docs/kes-testing/UPSTREAM_REGRESSION.md`。
不能据七模块专项结果声称所有原生用例或任意复杂过程已兼容。

旧实例 V009R001C010 的 2026-11-03 记录属于历史，
本轮结论不沿用旧版本 MySQL 函数 CALL 失败或 NOCOUNT 语法拒绝的结果。
