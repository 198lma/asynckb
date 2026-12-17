# GitHub issue 修改说明（2026-12-17）

核对仓库：`198lma/asynckb`；修改基线：`747d17c`。以下按当前未关闭 issue
逐项说明；PR #19 单独核对。本次实现修改集中在 `asynckb/kes.py`，没有修改
SQLAlchemy 方言架构、连接池或通信协议。

| 意见 | 修改结果 | 验证 |
| --- | --- | --- |
| [#14 奇数位十六进制](https://github.com/198lma/asynckb/issues/14) | MySQL BIT、SQL Server 二进制文本解码共享补零处理，奇数位左补 0，非法字符仍报错。 | 覆盖 0x0、0x1、0x01、0x1ff、0X0a、空字节及非法字符。 |
| [#15 日期时间边界](https://github.com/198lma/asynckb/issues/15) | 无时区 TIME 显式拒绝 aware time；DATE 标量和 tuple 解码统一接受含时间后缀的文本；小数秒归一化保留偏移，Z 转为 Python 3.9/3.10 支持的 +00:00。 | Python 3.10.12 覆盖 1/7 位小数、正负偏移、UTC、无偏移和非法文本；既有日期时间联库测试通过。 |
| [#16 MONEY locale](https://github.com/198lma/asynckb/issues/16) | 按 issue 要求先联库核实。三种 locale 均返回纯数字，保留现有 Decimal 解码，补充联库回归。 | C、en_US.UTF-8、zh_CN.UTF-8 下 MONEY/SMALLMONEY 共 6 组；正数、负数、零及各类型最大正数均精确返回 Decimal。 |
| [#17 Oracle 日秒间隔](https://github.com/198lma/asynckb/issues/17) | 补齐解码器，返回 timedelta；支持正负号、前导零天数、0～9 位小数秒；超过微秒精度的部分截断。 | 原生驱动与 SQLAlchemy 原生 Oracle INTERVAL 均完成正、负、零、跨天及微秒值往返；更新既有断言、测试方案、XMind、用户手册及发布说明。 |
| [#18 UUID 字符串](https://github.com/198lma/asynckb/issues/18) | UUID 参数接受 UUID 对象和合法字符串，字符串校验后规范化；非法字符串抛 ValueError，其他类型抛 TypeError。 | 标准字符串、32 位十六进制及 UUID 对象联库返回 UUID；非法绑定在公开接口抛 DataError，连接仍可使用。 |
| [#20 datetimeoffset 与布尔](https://github.com/198lma/asynckb/issues/20) | 补齐类型发现、动态 OID 注册和 aware datetime 编解码；保留时区，7 位小数截断到微秒；布尔文本 strip/lower 后严格解析。 | 编解码和实际 ConnectionSettings 注册测试通过。当前 SQL Server 实例没有 sys.datetimeoffset，往返测试按服务端能力跳过，不能计为联库通过。 |
| [#2 fetchsets 接口](https://github.com/198lma/asynckb/issues/2) | 沿用已确认需求：存储过程、多结果集验证场景及支持边界，不新增 fetchsets/nextset。当前单结果接口收到多个结果集会明确抛 UnsupportedClientFeatureError，避免合并业务数据。 | 三模式首空、中空、尾空、全空、不同列数及不同类型的过程场景继续回归，异常后连接可复用。 |
| [PR #19 货币文本清洗](https://github.com/198lma/asynckb/pull/19) | 未合并。#16 在本机实测未出现货币符号或千分位，无需引入推测格式的解析。 | 以 #16 的 6 组实库回归约束现有行为。 |

## 返回类型变更

Oracle `INTERVAL DAY TO SECOND` 由 `str` 改为 `datetime.timedelta`。
`INTERVAL YEAR TO MONTH` 仍为 `str`。需要旧文本表示的应用可显式注册
`format='text'`、`decoder=str` 的自定义 codec。无时区 TIME 参数不接受带有效
时区偏移的 `datetime.time`；`datetimeoffset` 参数要求 aware datetime。

## 实测环境与结果

- Python 3.10.12；MySQL 54321、Oracle 54322、SQL Server 54323，本地数据库 `test`。
- Oracle 实例：KingbaseES V009R002C016；SQL Server 实例：KingbaseES V009R004C019。
- 本次新增专项：35 个单元测试通过、8 个联库测试通过、1 个联库测试跳过。
- 三模式功能及评审回归：733 通过、1 跳过，无失败；不包含独立网络命名空间认证批次。
- 原有 KES 单元测试：71 通过；文档工具及评审非集成测试：111 通过、
  25 个 subTest 通过。
- 驱动与测试目录 flake8、compileall、git diff --check 通过；151 个测试点与源码索引一致。
- Word 仅更换相关正文文本，检查文本以外的 XML 结构一致；XMind 保留节点结构及格式。
- Word、XMind 及设计目录同步 KB-TYPE-009、025、032、033、035、036、038 的
  间隔、日期时间、布尔、UUID、BIT、货币及动态 OID 验证内容；仍为 151 个测试点、
  365 个设计场景，沿用 Rust 模板的“验证／验证条件”结构。

完整三模式 JUnit：
[github-issues-20261217.xml](../_static/kes-testing/github-issues-20261217.xml)。
新增回归代码：`tests/review/test_issue_codecs.py`。原有历史证据保持原始内容。

## CI 依赖修正

提交 d3b6d51 的 CI 因安装 SQLAlchemy 2.1 导致 5 个方言相关单元测试导入失败；
2.1 移除了现有适配器依赖的 `AsyncAdaptFallback_asyncpg_connection`。
发行包可选依赖、CI、Windows 安装说明及手册统一限制为 `SQLAlchemy>=2.0,<2.1`，
明确支持已验证的 2.0 系列。修正后本地原有单元测试 71 通过、评审单元测试 70 通过；
安装依赖解析确认选择 SQLAlchemy 2.0.59。

提交 30af17f 的 Windows CI 暴露认证测试收集问题：`fcntl`、`pwd` 仅适用于
POSIX，却在模块导入阶段加载，导致 Windows 无法收集其他单元测试。
将其移入本地 HBA 和 peer 认证场景，并在运行这些场景前检查模块可用性。
新增两个独立进程导入回归，模拟缺少这两个模块的环境；修正前均失败，修正后均通过。
修正后原有 KES 单元测试 71 通过、评审单元测试 72 通过。
