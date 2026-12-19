# Windows 驱动平台测试

本节规定 Windows 驱动客户端的测试环境、执行范围和运行步骤。被测 Python 驱动、
C 扩展和 asyncio 事件循环运行在 Windows；数据库服务连接三种 KES 模式。

## 环境与范围

Windows 10/11 或 Windows Server x64，CPython 3.9 及一个当前支持版本，
安装匹配的 MSVC C++ Build Tools。数据库服务可以部署在 Linux，
但被测 Python 驱动、C 扩展和 asyncio 事件循环必须在 Windows 运行。
使用默认 Proactor 事件循环，不在测试入口强制切换为 Selector。

执行连接与模式、占位符及异步协议、三模式类型/OID/Codec、查询/事务/语句资源、
连接池、SQLAlchemy 方言。各模式独有类型、过程语法和已知限制沿用相应测试预期，
不能因换平台而统一改成 PostgreSQL 结果。

认证模块需要另行提供数据库端已经配置好的 SCRAM、MD5、Cleartext、trust 和 cert
账号/证书，核对 Windows 客户端登录与查询。当前认证实验室依赖 Linux 本机 HBA
文件、Unix socket、用户/网络命名空间，不应直接在 Windows 运行或用跳过结果判通过。
peer、Linux MAC 路由交叉检查、ident 及隔离外部认证不从 Linux 外推为 Windows 通过。

## 执行

仓库提供手动工作流 `.github/workflows/kes-windows.yml`，需准备标签为
`self-hosted, Windows, X64, kes` 的 runner，并在 `kes-test` 配置环境密钥。
所有连接项必须配置，不在日志中输出密码或包含密码的 URL。

在项目根目录 PowerShell 执行以下命令，连接信息通过当前会话的
`ASYNCKB_KES_HOST/USER/PASSWORD/DATABASE` 及三个模式端口变量提供：

```powershell
python -m pip install --upgrade pip setuptools wheel
python -m pip install pytest pytest-asyncio 'SQLAlchemy[asyncio]>=2.0,<2.1' Cython
python -m pip install -v -e .
python -c "import asynckb, asyncio; print(asynckb.__version__); print(type(asyncio.new_event_loop()).__name__)"
python -X dev -W error::ResourceWarning -W error::RuntimeWarning -m pytest tests/kes --kes-mode all --ignore=tests/kes/authentication -q --assert=rewrite --tb=short -o junit_family=legacy --junitxml=windows-driver-results.xml
```

## 验收记录

保留操作系统/Python/MSVC/驱动版本、编译安装日志、三模式 JUnit、部署和执行截图。
逐项检查超时取消、断连恢复、池归还、动态 OID、时间/二进制类型、方言连接。
6 个 OUT 与多查询组合的严格预期失败仍为接口限制，不计为支持；
其他失败、错误及未经说明的跳过均需处理。
保留操作系统、Python、MSVC 和驱动版本，以及编译安装日志、三模式 JUnit、部署和执行记录。
认证场景记录服务端认证配置、客户端证书和对应的连接结果。
