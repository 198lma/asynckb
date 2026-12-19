# Wheel 安装部署及全量用例执行

## 1.0.0 离线安装

从 [发布清单](../DELIVERY.md) 选择与系统、架构和 CPython 版本匹配的目录。
在新的虚拟环境中进入该目录，核对 `SHA256SUMS` 后执行以下命令。

```bash
python -m pip install --no-index --find-links . "asynckb[alembic]==1.0.0"
python -m pip check
python -c "import asynckb; print(asynckb.__version__)"
python -c "from sqlalchemy.dialects import registry; print(registry.load('kingbase.asynckb'))"
```

仅使用驱动可改为 `asynckb==1.0.0`，使用 SQLAlchemy 可改为
`asynckb[sqlalchemy]==1.0.0`。运行完整测试还需同版本的测试源码、pytest、
pytest-asyncio 及认证专项依赖。以下带截图的流程记录的是 2026-12-17 的
0.31.0.post12 测试包，历史文件名和运行结果仅对应当时版本。

## 交付内容与依赖

- 驱动 wheel：必须与 Python 小版本、操作系统和 CPU 架构匹配。
  下文为 2026-12-17 本机测试包示例。正式发布的 Linux 包使用 manylinux2014 标签，
  Windows 包使用 win_amd64 标签。[各版本离线运行包](../DELIVERY.md) 另需配套测试依赖。
  `cp310-cp310-linux_x86_64` 只适用于 CPython 3.10、Linux x86_64，
  其他 Python 版本需要各自的 wheel。
- 配套测试包：与 wheel 构建提交一致，包含 `tests/`、`pyproject.toml` 及专项执行工具。
  wheel 不包含测试套件；只安装 wheel 不会获得测试代码。
- `asynckb.dialects.sqlalchemy` 是驱动自带的 SQLAlchemy 适配方言，已包含在
  wheel 中，无需另建或拉取方言仓库。第三方 `SQLAlchemy[asyncio]>=2.0,<2.1`、Alembic
  仍需安装，执行下面的依赖安装命令即可。
- 连接已有 KES MySQL、Oracle、SQL Server 三套测试实例；wheel 安装的是客户端驱动，
  不会安装数据库服务。准备数据库名、账号、密码及端口。
- 普通功能用例需要创建和清理临时对象；完整认证测试需要本机 HBA、角色管理及
  reload 权限；ROWVERSION 用例需要临时数据库创建和删除权限。

## 1. 准备独立目录

将配套交付包放到下载目录，再执行下列命令。该 ZIP 包包含驱动和依赖 wheelhouse、
同版本测试压缩包；文件名以本次交付为例，换版本时使用实际文件名。

```bash
mkdir -p ~/asynckb-wheel-test
cd ~/asynckb-wheel-test
unzip ~/下载/asynckb-wheel-test-da76047.zip
tar -xzf asynckb-tests-da76047.tar.gz
python3 --version
uname -m
ls wheelhouse
```

解压后应有 `tests/`、`tools/` 和 `pyproject.toml`；当前目录不应包含驱动源码目录
`asynckb/`。测试代码从配套压缩包获取，不需要安装另一份驱动源码。

## 2. 创建虚拟环境

```bash
python3 -m venv .venv-wheel
source .venv-wheel/bin/activate
which python
python -m pip --version
```

`which python` 应指向本目录 `.venv-wheel/bin/python`。Ubuntu/Debian 若提示
`ensurepip is not available`，先执行 `sudo apt-get install python3.10-venv`，
成功后重新创建环境并激活。虚拟环境激活前使用 `python3`；后续命令均在激活后执行。

![目录、Python 和虚拟环境核对](../_static/kes-testing/wheel-installation-20261217/01-environment.png)

## 3. 安装 wheel 和测试依赖

```bash
python -m pip install --upgrade pip
python -m pip install \
  ./wheelhouse/asynckb-0.31.0.post12-cp310-cp310-linux_x86_64.whl
python -m pip install pytest pytest-asyncio \
  'SQLAlchemy[asyncio]>=2.0,<2.1' alembic
python -m pip install -r tests/kes/authentication/requirements.txt
python -m pip check
```

`pip check` 应输出 `No broken requirements found.`。使用预编译 wheel 的机器
不需要 Cython、C 编译器或 Python 开发头文件；虚拟环境组件和 wheel 的系统兼容条件仍需满足。
离线环境先由交付方准备上述依赖及传递依赖的 wheel，统一放入 `wheelhouse/`，
跳过 pip 在线升级，并执行：

```bash
python -m pip install --no-index --find-links ./wheelhouse \
  ./wheelhouse/asynckb-0.31.0.post12-cp310-cp310-linux_x86_64.whl
python -m pip install --no-index --find-links ./wheelhouse \
  pytest pytest-asyncio 'SQLAlchemy[asyncio]>=2.0,<2.1' alembic
python -m pip install --no-index --find-links ./wheelhouse \
  -r tests/kes/authentication/requirements.txt
python -m pip check
```

以下截图为本机使用完整 wheelhouse 的离线安装结果。

![安装驱动及 SQLAlchemy、测试依赖](../_static/kes-testing/wheel-installation-20261217/02-installation.png)

## 4. 验证驱动和方言来源

```bash
python -c "import asynckb; print(asynckb.__version__); print(asynckb.__file__)"
python -c "import asynckb.dialects.sqlalchemy as d; print(d.__file__)"
python -c \
  "from sqlalchemy.dialects import registry; print(registry.load('kingbase.asynckb'))"
python -m pip show asynckb SQLAlchemy
```

驱动和方言路径都应位于 `.venv-wheel/lib/python3.10/site-packages/asynckb/`；
SQLAlchemy 方言入口应加载 `KESDialect_asynckb`。不要执行 `pip install -e .`，
也不要在包含 `asynckb/` 源码的项目根目录执行本节的 wheel 验证，否则可能导入工作区源码。

![验证 wheel 内的驱动、方言模块和方言入口](../_static/kes-testing/wheel-installation-20261217/03-import-validation.png)

## 5. 配置连接并运行单元、模式识别测试

将下列主机、账号、数据库及端口改为实际测试环境；密码使用隐藏输入，不写入脚本或截图。

```bash
export ASYNCKB_KES_HOST=127.0.0.1
export ASYNCKB_KES_USER=system
export ASYNCKB_KES_DATABASE=test
export ASYNCKB_KES_MYSQL_PORT=54321
export ASYNCKB_KES_ORACLE_PORT=54322
export ASYNCKB_KES_SQLSERVER_PORT=54323
read -rsp 'KES password: ' ASYNCKB_KES_PASSWORD
echo
export ASYNCKB_KES_PASSWORD
mkdir -p test-results
python -m pytest tests/kes tests/review -m unit -q --tb=short
python -m pytest tests/kes -k KB-CONN-001 --kes-mode all -v --tb=short
```

单元测试不连接数据库；模式识别用例应分别连接三种模式并通过。新开终端后需重新进入
部署目录、激活 `.venv-wheel` 并设置环境变量。

![单元测试及三模式自动识别](../_static/kes-testing/wheel-installation-20261217/04-unit-and-modes.png)

## 6. 执行三模式完整功能及评审回归

以下命令覆盖连接、占位符、类型编解码、查询与事务、连接池、存储过程与多结果集、
SQLAlchemy 方言及原有缺陷回归。SQLAlchemy 测试与其他用例一并执行，不需要单独仓库。
认证的临时角色及 HBA 配置由 fixture 建立并恢复。

```bash
python -m pytest tests/kes tests/review \
  --kes-mode all --kes-auth-configure-server \
  --ignore=tests/kes/authentication/test_external_authentication.py \
  --ignore=tests/kes/authentication/test_mac.py \
  --ignore=tests/kes/authentication/test_mac_whitelist.py \
  -q --tb=short -rs -o junit_family=legacy \
  --junitxml=test-results/wheel-full-suite.xml
```

这里排除的三个文件在下一批隔离认证中执行；不能只执行本批就认定所有认证场景已完成。

![从 wheel 执行三模式完整功能及评审回归](../_static/kes-testing/wheel-installation-20261217/05-functional-regression.png)

## 7. 执行隔离认证及 MAC 用例

在非 root Linux 用户下运行；准备 `unshare`、`iproute2`、可用的用户／网络命名空间和
三套 KES 服务端二进制、有效许可证。二进制路径及实例启动要求沿用配套测试包中的
`tests/kes/authentication/README.md`。命令自身建立命名空间，无需另运行一条 `unshare`。

换机器部署时，将下面路径替换为实际服务端安装目录。路径必须指向对应构建的 bin
目录，兼容模式以实例配置为准，不能只根据目录名字判断。随后检查命名空间及程序：

```bash
export ASYNCKB_KES_MYSQL_BIN=/实际MySQL模式安装目录/Server/bin
export ASYNCKB_KES_ORACLE_BIN=/实际Oracle模式安装目录/Server/bin
export ASYNCKB_KES_SQLSERVER_BIN=/实际SQLServer模式安装目录/Server/bin
test -x "$ASYNCKB_KES_MYSQL_BIN/initdb"
test -x "$ASYNCKB_KES_ORACLE_BIN/initdb"
test -x "$ASYNCKB_KES_SQLSERVER_BIN/initdb"
unshare -Urn sh -c 'ip link set lo up'
```

本机沿用测试代码中的已配置默认路径，无需重复设置以上三个变量。最后一条只检查
命名空间能力，不能代替下面的隔离运行器；执行失败时应先补齐系统工具或命名空间权限。

```bash
python -m tests.kes.authentication.run_isolated \
  --kes-mode all -o junit_family=legacy \
  --junitxml=test-results/wheel-isolated-suite.xml
```

本批覆盖 LDAP、RADIUS、证书、peer、ident、MAC 上传及白名单等隔离场景，
由测试启动临时数据库并在结束后清理。若实例启动失败，应查看 pytest 临时目录中的
服务端日志，核对二进制、许可证及启动权限。

![从 wheel 执行隔离认证及 MAC 测试](../_static/kes-testing/wheel-installation-20261217/06-isolated-authentication.png)

## 8. 专项执行与结果归档

上述两批覆盖全部 151 个 KES 测试点及评审回归。性能／短压另用同一 wheel 环境执行：

```bash
python tools/run_kes_performance.py \
  --output test-results/wheel-performance.json
```

上游 PostgreSQL 原生回归按方案第 7.5 节单独准备原版 asyncpg 测试和 PostgreSQL 实例，
与 KES 三模式结果分别统计，不属于 SQLAlchemy 方言仓库安装步骤。

归档 wheel 文件名及校验值、Python／系统版本、驱动和方言导入路径、安装日志、截图及
两批 JUnit。检查失败、错误和跳过原因，不能把未执行的场景计为通过。

本次 wheel 实测：单元测试 143 项通过；三模式功能及评审回归 735 项通过、1 项跳过；
隔离认证及 MAC 48 项通过。两批完整回归合计 783 项通过、1 项跳过、0 失败。
跳过项是当前 SQL Server 实例不提供 sys.datetimeoffset 的往返测试。
本批未重复执行性能／短压及原生 PostgreSQL 对照，执行步骤和统计仍按各自专项保留。
详细记录见同目录 `WHEEL_VALIDATION_20261217.md`。
