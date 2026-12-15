# 2026-12-14 代码评审修复及回归

本次修复对应九项代码评审意见。测试先复现问题，再验证修复后的业务行为；没有通过放宽数据精度、Schema 或异常恢复断言来消除失败。

## 修改内容

| 评审项 | 修改结果 | 主要源码 |
| --- | --- | --- |
| 1. Oracle Schema | 删除强制省略 Schema 的编译器；显式 Schema 和 Schema 翻译保留。实库使用不同 Schema 的同名表验证增删改查，确认另一张表不受影响 | `asynckb/dialects/sqlalchemy.py` |
| 2. 多结果集混合 | 单结果接口检测到第二组结果时，完整接收协议响应后抛出 `UnsupportedClientFeatureError`；不同业务结果不会混入一个列表，异常后连接仍可使用 | `asynckb/protocol/coreproto.pyx`、`protocol.pyx` |
| 3. 参数方向计数 | 按当前 MySQL、Oracle、SQL Server 模式进行词法分析，保护各模式注释、字符串和标识符；不再统一调用 SQL Server 计数函数 | `asynckb/kes.py`、`connection.py` |
| 4. 缓存回收 | 按预编译对象身份检查缓存引用；相同转换 SQL 的另一对象不会阻止旧对象清理。三模式实库核对服务端预编译语句回收 | `asynckb/connection.py` |
| 5. Oracle 默认值反射 | 仅在受保护的字符串、标识符和注释之外识别类型转换，保留 `'A::B'` 等业务值；实库验证反射结果和插入默认值 | `asynckb/dialects/sqlalchemy.py` |
| 6. Decimal 精度 | 声明驱动原生支持 Decimal，避免 SQLAlchemy 中间转换成 float；三模式验证 `Numeric(38,18)` 精确往返 | `asynckb/dialects/sqlalchemy.py` |
| 7. TIME / UUID 重复转换 | MySQL TIME 直接保留驱动已解码的 time / timedelta，包括负数和超过 24 小时的值；SQL Server 使用原生 UUID，兼顾 `as_uuid=False` 字符串返回 | `asynckb/dialects/sqlalchemy.py` |
| 8. DEALLOCATE | 使用词法分析识别合法注释、引号和语句边界；驱动与 SQLAlchemy 缓存同步失效，引号内 `ALL` 作为语句名处理 | `asynckb/kes.py`、`connection.py`、`dialects/sqlalchemy.py` |
| 9. 架构及超时 | Engine 方言类保持不变，固定委托给首次连接检测到的模式；每次物理连接创建及池取出时检查模式，关闭或失效异模式连接；固定委托方言同时转发 SQLAlchemy 事件分发，保证 `do_execute` 等事件在连接前后注册均生效。SQL Server 批量事务移到 Connection 层；事务准备、执行和提交共享操作超时预算，失败恢复使用单独的有界预算，保留原始异常 | `asynckb/dialects/sqlalchemy.py`、`connection.py`、`prepared_stmt.py`、`protocol/protocol.pyx` |

后续代码复核补充：SQL Server 外层事务内取消 `SAVEPOINT` 时，服务端可能已执行保存点命令而客户端尚未收到响应。当前通过协议发送计数判断准备命令是否发出：已发出则尝试恢复，未发出则不回滚不存在的保存点。分别验证发送前取消与服务端接受后响应中断，避免破坏外层事务。

专项用例位于 `tests/review/test_review_regressions.py`，逐项对应关系见 `tests/review/README.md`。原有七模块用例仍验证 CALL 输出参数、事务回滚、各模式类型处理和 SQLAlchemy 行为。

## 多结果集范围

本次没有新增 `nextset()` 或多结果集返回接口。`fetch()`、`fetchrow()`、`fetchval()` 及对应预编译查询接口遇到多组结果会明确报不支持，包括空结果集及 OUT 参数与查询结果混合场景。

不带参数的 `execute()` 仍返回命令状态，不读取业务行；`executemany()` 丢弃结果行，只验证执行及事务行为。返回查询行的批量接口遇到单次调用产生多组结果时同样明确报不支持。错误发生前数据库可能已经执行 SQL，需要原子性时应由调用方使用事务。

此前六项 OUT 与多结果集组合用例记录为 `ProtocolError` 预期失败；本次改为验证明确的不支持异常及连接恢复，六项验证通过，不能据此表述为该组合已支持。

## 回归结果

环境：Linux、Python 3.10.12，三种 KES 兼容模式及 PostgreSQL 14.25。

| 范围 | 结果 |
| --- | --- |
| 三模式功能和现有实例认证 | 612 通过 |
| 隔离实例认证 | 48 通过 |
| 新增代码评审专项 | 39 通过 |
| 上述 KES 测试合计 | 699 通过，无失败、跳过或预期失败 |
| PostgreSQL 上游原生对照 | asyncpg 与 asynckb 均为 308 通过、4 跳过、643 个 subTest 通过，结果差异为 0 |
| 文档和追踪工具测试 | 38 通过、3 个 subTest 通过 |
| wheel 独立安装 | 从独立目录导入安装包，39 项专项测试通过 |

`flake8`、`git diff --check` 及 151 个测试方案编号的代码对应检查均通过。构建的 Linux CPython 3.10 wheel 为 `asynckb-0.31.0.post12-cp310-cp310-linux_x86_64.whl`，SHA256 为 `0fd2e5ec35b2c9a29873a0caee3182d613df1b1081417854742a7ca4f145a384`。

PostgreSQL 的四项跳过在两套驱动中一致：三项需要未安装的 `k5test`，一项 SSPI 仅适用于 Windows。本次结果不代表已完成 Windows 实测。

以上表格与 wheel 为 2026-12-14 历史记录，见 `docs/_static/kes-testing/review-20261214/`。

2026-12-15 完成新增预审场景并实跑三模式：现行 151 个测试点、365 个设计场景，663 个活动 KB 节点通过，评审专项另有 75 项通过，共 738 项，无失败或跳过。新增修复 SQL Server BIT 参数被 SQLAlchemy 转为 int，以及事务准备命令尚未发送时错误回滚保存点的问题。Word、XMind、评审逐项回复同步到本轮结果，原始证据位于 `docs/_static/kes-testing/review-20261215/`。

同日上传前复核：三模式功能及评审再次执行 690 项通过；单元入口 71 项通过；工具与评审单元测试 76 项通过、25 个 subTest 通过。新建 wheel 并在源码目录外独立安装，75 项评审测试全部通过。flake8、编号追踪及 git diff --check 均通过。该 wheel SHA256 为 `99c03c20a7c1aafe907a746caca1630363dac6f277896cd9e08eb168a6a472bc`；wheel 不纳入源码仓库。隔离认证及性能结论分别引用本日已完成的 48 项认证记录和 21 组性能记录。
