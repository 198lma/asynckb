# Wheel 部署验证记录（2026-12-17）

驱动基线：`da76047062baa16a3dbf8f22744908ca37ffcd40`。

- Python 3.10.12；Ubuntu Linux x86_64。
- Wheel：`asynckb-0.31.0.post12-cp310-cp310-linux_x86_64.whl`。
- SHA256：`bab31489d6f51d5d035d4b22aff785bb3a6bac80b3031e75919fab72f24cd8d0`。
- 独立目录：`/home/rootdba/asynckb-wheel-test`；虚拟环境 `.venv-wheel`。
- 驱动从虚拟环境 `site-packages/asynckb` 加载；目录中没有 `asynckb/` 驱动源码。
- SQLAlchemy 2.0.59；适配方言由同一 wheel 内的
  `asynckb.dialects.sqlalchemy` 提供，`kingbase.asynckb` 入口加载成功。
- 安装使用配套离线 wheelhouse，不使用原虚拟环境的 site-packages；`pip check` 通过。
- 配套测试代码通过 `git archive` 从相同基线导出。

| 验证内容 | 结果 |
| --- | --- |
| KES 及评审单元测试 | 143 通过 |
| 三模式自动识别连通性 | 3 通过 |
| 三模式完整功能及评审回归 | 735 通过、1 跳过 |
| 隔离外部认证及 MAC | 48 通过 |

单元测试和模式识别已包含在完整回归内，不重复累加。两批完整回归合计
783 通过、1 跳过、0 失败、0 错误；覆盖全部 151 个 KES 测试点及评审回归。
跳过项为 `test_sqlserver_datetimeoffset_round_trip_when_server_provides_type`，
原因是本机 KES SQL Server 实例没有 `sys.datetimeoffset`。
本批未重复执行性能／短压及原生 PostgreSQL 对照，不将其历史结果计入本次 wheel 统计。

截图、命令日志、JUnit 和 wheelhouse 校验清单：
`docs/_static/kes-testing/wheel-installation-20261217/`。
安装操作见 [Wheel 安装部署及全量用例执行](WHEEL_INSTALLATION_TESTING.md)，
同样的步骤和六张局部终端截图已补入 Word 测试方案第 7.6 节。

配套离线交付包：`~/下载/asynckb-wheel-test-da76047.zip`。
包含驱动及依赖 wheel、同版本测试压缩包、操作说明及校验清单；不包含数据库服务端软件。
