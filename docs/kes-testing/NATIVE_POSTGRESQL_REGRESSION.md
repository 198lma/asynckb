# 原生 PostgreSQL 上游用例对照

实测日期：2026-12-10。服务端：PostgreSQL 14.25 (Ubuntu 14.25-0ubuntu0.22.04.2) on x86_64-pc-linux-gnu, compiled by gcc (Ubuntu 11.4.0-1ubuntu1~22.04.3) 11.4.0, 64-bit。

## 验证方法

参照 Rust 测试方案，在同一原生 PostgreSQL 实例上分别运行上游 asyncpg 测试。原版使用 asyncpg 0.31.0 wheel，改造版使用 asynckb 0.31.0.post12；Python、客户端操作系统和数据库实例相同，顺序执行，测试数据库由用例自行创建和清理。

测试副本仅将 Python 导入改为 asynckb，并调整明确断言 asyncpg 包模块名的对象名称文案。业务 SQL、输入数据、功能断言均不改。排除 test__sourcecode.py，该文件只执行 lint 和类型检查，不验证运行时数据库行为。执行入口为 `tools/run_pg_upstream_comparison.py`。

## 执行结果

| 驱动 | 测试用例 | 通过 | 跳过 | 失败 | 子测试通过 |
| --- | ---: | ---: | ---: | ---: | ---: |
| asyncpg 0.31.0 | 312 | 308 | 4 | 0 | 643 |
| asynckb 0.31.0.post12 | 312 | 308 | 4 | 0 | 643 |

两边逐项结果差异：0。差异清单为空；两边均为 308 项通过、4 项跳过、0 项失败，643 个 subTest 通过。4 项跳过为未安装 k5test 的 3 个 Kerberos 用例及仅适用于 Windows 的 1 个 SSPI 用例。pytest 报告另有 4 条 asyncio 资源清理警告；该警告在原版和 asynckb 两边均出现。

## 可追溯证据

comparison.json 记录服务端 system_identifier、Python 和平台、驱动版本及导入路径、逐项结果和差异。asyncpg.log / asynckb.log 保存完整执行日志；对应 JUnit XML 保存于同目录。namespace-adjustments.patch 列出 asynckb 测试副本的调整。
