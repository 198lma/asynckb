"""Keep the reviewed Word designs and refine their verifiable scenarios."""

import ast
import json
from pathlib import Path
import re

from docx import Document

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs/kes-testing"
MODE_NAMES = {"mysql": "MySQL", "oracle": "Oracle", "sqlserver": "SQL Server"}


def scene(name, inputs, action, expected, mode="common"):
    return {
        "name": name,
        "input": inputs,
        "action": action,
        "expected": expected,
        "mode": mode,
    }


def classification(identifier):
    module, number = identifier.split("-")[1:]
    number = int(number)
    if module == "SA" or module == "TYPE" and number != 6:
        return "适配修改项"
    if module == "CONN":
        return "原有能力回归" if number == 7 else "适配修改项"
    if module == "PROTO":
        if number in {20, 24, 33, 35}:
            return "原有能力回归"
        return "适配修改项" if number < 20 or number > 35 else "修改路径回归"
    if module == "EXEC":
        if number in {24, 28, 29, 30, 31, 49, 50, 51, 52, 55, 56, 57}:
            return "场景限制验证"
        if number in {4, 13, 14, 15, 16, 20, 22, 23, 26, 27, 34, 35, 36, 53, 54}:
            return "适配修改项"
        return "原有能力回归"
    if module == "POOL" and number in {5, 6, 7, 9, 10, 13}:
        return "修改路径回归"
    if module == "AUTH" and number in {17, 22, 23}:
        return "适配修改项"
    return "原有能力回归"


def extract_designs(manifest):
    designs = {}
    current = None
    category = None
    for p in Document(DOCS / "asynckb驱动测试方案.docx").paragraphs:
        if p.style.name == "Heading 3" and p.text.startswith("8."):
            category = re.sub(r"^8\.\d+\.\d+\s+", "", p.text).removesuffix("（本次适配）")
        if p.style.name.startswith("Heading"):
            match = re.match(r"KB-[A-Z]+-\d{3}", p.text)
            current = match.group() if match else None
            if current:
                designs[current] = {"category": category}
        if current:
            for prefix, key in (
                ("配置值／输入：", "input"),
                ("触发：", "action"),
                ("预期结果：", "expected_result"),
            ):
                if p.text.startswith(prefix):
                    designs[current][key] = p.text[len(prefix) :]
    additions = {
        "KB-CONN-011": (
            "模式识别与参数优先级",
            "pg、postgres、postgresql、all、空串、unknown、整数 1",
            "调用公开 connect()，目标为本机未使用端口 1。",
            "在网络连接前抛 ClientConfigurationError，不接受非三模式的显式 kes_mode。",
        ),
        "KB-PROTO-036": (
            "占位符编号与语义保护",
            "编号 1、32767、32768、前导零、大小写名称和注释",
            "执行 SQL 改写和绑定位置计数。",
            "合法边界保留，32768 被拒绝；Oracle 和 SQL Server 名称均区分大小写，仅完全同名时复用；注释不计参数。",
        ),
        "KB-PROTO-037": (
            "参数绑定接口与缓存复用",
            "三模式原生占位符；算术表达式；带参数双 SELECT",
            "实际连接数据库执行，并在错误后执行 SELECT 987。",
            "表达式输入 41 返回 42；SQL Server 双 SELECT 抛 "
            "UnsupportedClientFeatureError；MySQL／Oracle 拒绝该带参数批次，"
            "SQLSTATE 42601；后续查询正常。",
        ),
    }
    for identifier, values in additions.items():
        designs[identifier] = dict(
            zip(("category", "input", "action", "expected_result"), values)
        )
    designs = {case["id"]: designs[case["id"]] for case in manifest}
    for case in manifest:
        design = designs[case["id"]]
        design["kind"] = classification(case["id"])
        design["test_group"] = (
            "错误及边界验证"
            if any(
                word in case["title"]
                for word in (
                    "非法",
                    "错误",
                    "拒绝",
                    "失败",
                    "边界",
                    "超时",
                    "取消",
                )
            )
            else "正常功能验证"
        )
        tree = ast.parse((ROOT / case["nodeid"].split("::")[0]).read_text())
        function = next(
            n
            for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name == case["nodeid"].split("::")[1]
        )
        modes = [
            m
            for m in MODE_NAMES
            if m + "_config" in [a.arg for a in function.args.args]
        ]
        mode = modes[0] if len(modes) == 1 else "common"
        # Each expected check becomes a separate scene; the shared setup stays
        # explicit, so a negative assertion cannot be mistaken for a success.
        checks = [
            s.strip()
            for s in design["expected_result"].split("；")
            if s.strip()
        ]
        design["scenarios"] = [
            scene(
                check.rstrip("。"),
                design["input"],
                design["action"],
                check,
                mode,
            )
            for check in checks
        ]
    return designs


def refine(designs, manifest):
    def put(identifier, scenes):
        designs[identifier]["scenarios"] = scenes
        designs[identifier]["expected_result"] = "；".join(
            s["expected"].rstrip("。") for s in scenes
        )

    designs["KB-EXEC-034"]["input"] = (
        "SQL Server 外层事务已写入 id=100；批次重复键或大参数迭代器中途异常；"
        "executemany／fetchmany／预编译语句；事务对象及手动事务"
    )
    designs["KB-EXEC-034"]["action"] = (
        "捕获批次异常后核对表数据和事务状态；事务对象提交，手动事务回滚。"
    )
    put("KB-EXEC-034", [
        scene(
            "批次约束异常保持原子性及外层事务可用",
            "事务外 id=1、事务内 id=100；批次插入 id=2 后重复 id=1",
            "通过三种 API 执行，捕获异常，再提交或回滚外层事务。",
            "抛 UniqueViolationError；失败批次不留下 id=2；外层 id=100 在提交后保留、回滚后撤销。",
            "sqlserver",
        ),
        scene(
            "已发送大批量参数后迭代异常不被保存点清理覆盖",
            "外层事务 id=100；单条 INSERT 的 10 组参数各含 32KB 文本，随后抛 ZeroDivisionError",
            "三种 API 及两种事务入口；捕获原异常，核对数据，再提交或回滚。",
            "重新抛出同一异常对象；无保存点错误；失败批次全部撤销；外层此前写入及事务状态保留，最终提交／回滚正确。",
            "sqlserver",
        ),
    ])

    # These pure parsing cases use literal parameter matrices. Preserve every
    # row as an independent small scene instead of summarizing the whole test.
    for identifier in (
        "KB-PROTO-001",
        "KB-PROTO-002",
        "KB-PROTO-008",
        "KB-PROTO-009",
        "KB-PROTO-036",
    ):
        case = next(c for c in manifest if c["id"] == identifier)
        path, function_name = case["nodeid"].split("::")
        tree = ast.parse((ROOT / path).read_text())
        fn = next(
            n
            for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == function_name
        )
        decorator = next(
            d
            for d in fn.decorator_list
            if isinstance(d, ast.Call)
            and isinstance(d.func, ast.Attribute)
            and d.func.attr == "parametrize"
        )
        fields = [
            s.strip() for s in ast.literal_eval(decorator.args[0]).split(",")
        ]
        scenes = []
        for values in ast.literal_eval(decorator.args[1]):
            row = dict(zip(fields, values if len(fields) > 1 else (values,)))
            mode = row.get("mode", "sqlserver") or "common"
            query = row["query"]
            if identifier == "KB-PROTO-001":
                action = "先改写占位符，再识别内部例程签名；此步骤不执行 SQL。"
                expected = (
                    "内部识别结果为 " + repr(row["expected"])
                    if row["expected"] is not None
                    else "内部签名识别返回 None；不代表数据库执行失败。实际执行另见 KB-PROTO-037。"
                )
            elif "expected" in row:
                action = "比较改写后的完整 SQL；边界用例同时检查绑定位置计数。"
                expected = row["expected"]
            else:
                action = "改写 SQL，不向数据库发送业务语句。"
                expected = (
                    "抛 InterfaceError，不生成有歧义或非法编号的绑定语句。"
                )
            scenes.append(
                scene(
                    query.rstrip().replace("\n", "\\n"),
                    query,
                    action,
                    expected,
                    mode,
                )
            )
        put(identifier, scenes)

    put(
        "KB-PROTO-004",
        [
            scene(
                "CALL 后 # 注释含 $9",
                "CALL demo(?, ?) # 返回写入 $9\n",
                "改写 MySQL 参数。",
                "CALL demo($1, $2) # 返回写入 $9\n；注释内 $9 不占绑定位置。",
                "mysql",
            ),
            scene(
                "反引号与行注释保护",
                "SELECT `?``?`, ? # ?\n, ?",
                "改写 MySQL 参数。",
                "SELECT `?``?`, $1 # ?\n, $2",
                "mysql",
            ),
            scene(
                "Oracle q 方括号引号",
                "SELECT q'[a :x ' :x]', :x",
                "改写 Oracle 参数。",
                "SELECT q'[a :x ' :x]', $1",
                "oracle",
            ),
            scene(
                "Oracle q 自定义分隔符",
                "SELECT q'!a :x ' :x!', :x",
                "改写 Oracle 参数。",
                "SELECT q'!a :x ' :x!', $1",
                "oracle",
            ),
            scene(
                "SQL Server 方括号及系统变量",
                "SELECT [@x]]@x], @@ROWCOUNT, @x",
                "改写 SQL Server 参数。",
                "SELECT [@x]]@x], @@ROWCOUNT, $1",
                "sqlserver",
            ),
            scene(
                "E 字符串转义",
                r"SELECT E'it\'s :x', :x",
                "改写 Oracle 参数。",
                r"SELECT E'it\'s :x', $1",
                "oracle",
            ),
            scene(
                "关闭 standard_conforming_strings",
                r"SELECT 'it\'s ?', ?",
                "按反斜杠转义规则改写。",
                r"SELECT 'it\'s ?', $1",
                "mysql",
            ),
        ],
    )
    put(
        "KB-CONN-005",
        [
            scene(
                "合法显式模式归一化",
                "None、MySQL、ORACLE、SQLSERVER",
                "调用 normalize_mode。",
                "None 保持 None，三模式规范为小写。",
            ),
            scene(
                "拒绝非法显式模式",
                "postgres",
                "调用 normalize_mode；其他非法输入见 KB-CONN-011。",
                "抛 ClientConfigurationError。",
            ),
            scene(
                "服务端 PG 模式检测结果",
                "pg、postgres、postgresql、unknown、None",
                "单元验证 normalize_detected_mode。",
                "返回 None，选择原生路径；没有连接真实 KES PG 实例，不作为 PG 集成通过证据。",
            ),
        ],
    )
    put(
        "KB-CONN-011",
        [
            scene(
                "显式非法模式 " + repr(value),
                repr(value),
                "调用 connect(host='127.0.0.1', port=1, kes_mode=上述值)。",
                "抛 ClientConfigurationError，而非网络连接错误。",
            )
            for value in (
                "pg",
                "postgres",
                "postgresql",
                "all",
                "",
                "unknown",
                1,
            )
        ],
    )
    put(
        "KB-CONN-006",
        [
            scene(
                "DSN 编码及服务端设置",
                "%6b%65%73%5f%6d%6f%64%65=mysql；application_name=kes_test",
                "解析 DSN。",
                "kes_mode 为 mysql，不进入 server_settings；application_name 保留。",
            ),
            scene(
                "显式参数优先",
                "DSN 指定 mysql，显式 kes_mode='oracle'",
                "解析 DSN 和显式参数。",
                "最终模式 oracle。",
            ),
        ],
    )
    put(
        "KB-PROTO-013",
        [
            scene(
                "重复具名与保留编号",
                "当前模式具名占位符和 $1／$2 混合",
                "实际执行两种排列。",
                "两种排列均得到 23。",
                mode,
            )
            for mode in ("oracle", "sqlserver")
        ]
        + [
            scene(
                "Oracle 名称大小写",
                "SELECT CAST(:Name AS INT)+CAST(:name AS INT)，args=(7,9)",
                "通过位置参数 Bind 执行。",
                "大小写不同的名称分别绑定，返回 16；完全同名时复用；不是字典按名传参 API。",
                "oracle",
            ),
            scene(
                "SQL Server 名称大小写",
                "SELECT CAST(@Name AS INT)+CAST(@name AS INT)，args=(7,9)",
                "通过位置参数 Bind 执行。",
                "两个名称占不同位置，返回 16；不是字典按名传参 API。",
                "sqlserver",
            ),
            scene(
                "MySQL 问号字面量",
                "真实 ? 参数及字符串 '?'",
                "实际执行。",
                "返回 (10,'?')，字符串问号不占位置。",
                "mysql",
            ),
        ],
    )
    put(
        "KB-PROTO-037",
        [
            s
            for mode in MODE_NAMES
            for s in (
                scene(
                    "表达式参数绑定",
                    "SELECT CAST(当前模式占位符 AS INT)+1；args=(41,)",
                    "通过 fetchval 实际执行。",
                    "返回 42。",
                    mode,
                ),
                scene(
                    "带参数双 SELECT",
                    "SELECT CAST(参数1 AS INT); SELECT CAST(参数2 AS INT)；args=(7,9)",
                    "通过 fetch 实际执行，随后执行 SELECT 987。",
                    (
                        "抛 UnsupportedClientFeatureError，不合并两个结果集；后续查询返回 987。"
                        if mode == "sqlserver"
                        else "抛 PostgresSyntaxError，SQLSTATE 42601；后续查询返回 987。"
                    ),
                    mode,
                ),
            )
        ],
    )

    for identifier in (
        "KB-EXEC-020",
        "KB-EXEC-053",
        "KB-EXEC-055",
        "KB-EXEC-056",
    ):
        scenes = []
        for mode in MODE_NAMES:
            sqlserver = mode == "sqlserver"
            if identifier == "KB-EXEC-020":
                prefix = "(0, " if sqlserver else "("
                for name, inputs, expected in (
                    (
                        "IN／INOUT／OUT 首次调用",
                        "CALL proc($1,$2,$3)；parameter_modes=('in','inout','out')；(2,5,None)",
                        prefix + "7,'done')",
                    ),
                    (
                        "重复调用",
                        "同一预编译对象；(3,10,None)",
                        prefix + "13,'done')",
                    ),
                    (
                        "INOUT 为 NULL",
                        "同一预编译对象；(1,None,None)",
                        prefix + "None,'done')",
                    ),
                    (
                        "批量输出参数",
                        "fetchmany([(1,20,None),(2,30,None)])",
                        "尾两列依次为 (21,'done')、(32,'done')",
                    ),
                    (
                        "executemany 调用",
                        "executemany([(1,1,None)])",
                        "命令完成，后续 SELECT 987 返回 987",
                    ),
                ):
                    scenes.append(
                        scene(
                            name,
                            inputs + "；缓存 0／100",
                            "按当前模式定义过程，再通过预编译接口执行。",
                            expected,
                            mode,
                        )
                    )
                if sqlserver:
                    scenes.append(
                        scene(
                            "EXEC 绑定调用",
                            "EXEC proc $1,$2,$3；(2,5,None)",
                            "显式声明 in、inout、out。",
                            "返回 (0,7,'done')。",
                            mode,
                        )
                    )
            elif identifier == "KB-EXEC-053":
                for name, action in (
                    ("纯 OUT 与 NULL", "fetchrow(None,None)"),
                    ("纯 OUT 重复调用", "同一对象再次 fetchrow(None,None)"),
                    ("纯 OUT 批量", "fetchmany 两组 (None,None)"),
                ):
                    scenes.append(
                        scene(
                            name,
                            "两个纯 OUT；缓存 0／100；声明 ('out','out')",
                            action,
                            "每次返回 "
                            + ("(0,42,None)" if sqlserver else "(42,None)"),
                            mode,
                        )
                    )
            elif identifier == "KB-EXEC-055":
                for invocation in ("SELECT", "CALL", "CALL-explicit-IN"):
                    for value, expected in ((41, 42), (7, 8), (None, None)):
                        scenes.append(
                            scene(
                                f"{invocation} 输入 {value}",
                                f"函数返回输入加 1；输入 {value}",
                                "准备并执行函数调用；SQL Server CALL 同时对比字面量和 SELECT。",
                                (
                                    "CALL 返回 []；SELECT 返回 "
                                    + repr(expected)
                                    if sqlserver and invocation != "SELECT"
                                    else "返回 " + repr(expected)
                                ),
                                mode,
                            )
                        )
            else:
                scenes.append(
                    scene(
                        "OUT 与两组查询同时返回",
                        "IN／INOUT／OUT；首次输入 2、5、NULL；"
                        "重复输入 3、10、NULL 和 1、NULL、NULL；缓存 0／100",
                        "显式声明参数方向，首次、重复及 NULL 输入分别执行；每次异常后查询常量 987。",
                        "每次均抛 UnsupportedClientFeatureError，不返回跨结果集合并行；"
                        "随后查询返回 987，连接可继续使用。该组合不作为支持能力。",
                        mode,
                    )
                )
        put(identifier, scenes)

    put(
        "KB-EXEC-054",
        [
            scene(
                operation + " RETURNING INTO",
                "Oracle 匿名块；输出 id 和文本",
                "在事务内执行 "
                + operation
                + "，核对输出及表数据，然后回滚并复查。",
                "输出及操作后表数据正确，回滚后恢复操作前表数据。",
                "oracle",
            )
            for operation in ("INSERT", "UPDATE", "DELETE")
        ],
    )
    put(
        "KB-EXEC-049",
        [
            scene(
                api + " / " + query,
                query,
                "通过 " + api + " 执行原 ZIP SQL，再执行 SELECT 987。",
                (
                    "返回命令状态 SELECT 1，不返回行。"
                    if api == "execute"
                    else "抛 UnsupportedClientFeatureError，不返回跨结果集合并行。"
                )
                + "后续查询返回 987。",
                "sqlserver",
            )
            for query in ("select 1; select 2;", "select 1 select 2")
            for api in ("execute", "fetch", "prepare().fetch")
        ],
    )
    put(
        "KB-EXEC-050",
        [
            scene(
                "NOCOUNT " + setting,
                "SET NOCOUNT " + setting,
                "执行原 ZIP 设置语法，再执行 SELECT 987。",
                "返回 SET，后续查询返回 987。",
                "sqlserver",
            )
            for setting in ("ON", "OFF")
        ],
    )
    put(
        "KB-EXEC-051",
        [
            scene(
                f"{separator_name} / NOCOUNT {setting} / {api} / {binding}",
                f"SET NOCOUNT {setting}；两条 INSERT 加一条 UPDATE；{separator_name}；{binding}",
                "通过 " + api + " 执行原写法，查询真实表数据与 nocount 设置。",
                "设置生效；最终为 [(1,'updated'),(2,'yy')]；"
                + ("命令状态非空" if api == "execute" else "DML 行列表为 []")
                + "；后续 SELECT 987 正常。",
                "sqlserver",
            )
            for separator_name in ("分号分隔", "空格分隔")
            for setting in ("ON", "OFF")
            for api in ("execute", "fetch", "prepare().fetch")
            for binding in ("字面量", "位置参数")
        ],
    )
    designs["KB-EXEC-051"][
        "input"
    ] = "SQL Server ZIP 原始 SET NOCOUNT ON／OFF；多 INSERT／UPDATE；分号或空格；字面量或参数；三接口"
    designs["KB-EXEC-018"]["category"] = "批量执行、错误原子性与模式差异"
    matrices = {
        "KB-TYPE-017": (
            "mysql",
            [
                ("INT", "1", "1"),
                ("SMALLINT", "2", "2"),
                ("BIGINT", "3", "3"),
                ("DECIMAL(10,2)", "Decimal('4.50')", "Decimal('4.50')"),
                ("FLOAT", "1.25", "1.25"),
                ("DOUBLE", "2.5", "2.5"),
                ("VARCHAR(20)", "'v'", "'v'"),
                ("TEXT", "'text'", "'text'"),
                ("BLOB", "b'blob'", "b'blob'"),
                ("VARBINARY(20)", "b'var'", "b'var'"),
                ("DATE", "date(2025,1,2)", "date(2025,1,2)"),
                ("TIME(6)", "time(3,4,5,6000)", "time(3,4,5,6000)"),
                (
                    "DATETIME(6)",
                    "datetime(2025,1,2,3,4,5,6000)",
                    "相同 datetime",
                ),
                (
                    "TIMESTAMP(6)",
                    "datetime(2025,1,2,3,4,5,6000)",
                    "相同 datetime",
                ),
                ("JSON", "'{}'", "'{}' 文本"),
                ("BIT(8)", "b'\\x05'", "b'\\x05'"),
            ],
        ),
        "KB-TYPE-018": (
            "oracle",
            [
                ("INTEGER", "1", "1"),
                ("NUMBER(10,2)", "Decimal('2.50')", "Decimal('2.50')"),
                ("BINARY_FLOAT", "1.25", "1.25"),
                ("BINARY_DOUBLE", "2.5", "2.5"),
                ("CHAR(5)", "'c'", "'c    '"),
                ("NCHAR(5)", "'n'", "'n    '"),
                ("VARCHAR2(20)", "'v'", "'v'"),
                ("NVARCHAR2(20)", "'nv'", "'nv'"),
                ("CLOB", "'clob'", "'clob'"),
                ("NCLOB", "'nclob'", "'nclob'"),
                ("BLOB", "b'blob'", "b'blob'"),
                ("BYTEA", "b'var'", "b'var'"),
                (
                    "DATE",
                    "datetime(2025,1,2,3,4,5)",
                    "保留时分秒的相同 datetime",
                ),
                ("TIMESTAMP", "datetime(2025,1,2,3,4,5)", "相同 datetime"),
                (
                    "TIMESTAMP WITH TIME ZONE",
                    "上述 datetime，UTC",
                    "相同 UTC datetime",
                ),
                (
                    "INTERVAL DAY TO SECOND",
                    "timedelta(days=1,seconds=2)",
                    "timedelta(days=1,seconds=2)",
                ),
                ("INTERVAL YEAR TO MONTH", "'+02-03'", "'+02-03'"),
                ("BOOLEAN", "True", "True"),
            ],
        ),
        "KB-TYPE-019": (
            "sqlserver",
            [
                ("INT", "1", "1"),
                ("BIT", "True", "True"),
                ("TINYINT", "255", "255"),
                ("MONEY", "Decimal('123.4500')", "相同 Decimal"),
                ("DATE", "date(2025,1,2)", "相同 date"),
                ("TIME(6)", "time(3,4,5,123456)", "相同 time"),
                (
                    "DATETIME2(6)",
                    "datetime(2025,1,2,3,4,5,123456)",
                    "相同 datetime",
                ),
                ("DATETIME", "datetime(2025,1,2,3,4,5)", "相同 datetime"),
                ("SMALLDATETIME", "datetime(2025,1,2,3,4)", "相同 datetime"),
                (
                    "UNIQUEIDENTIFIER",
                    "UUID('12345678-1234-5678-1234-567812345678')",
                    "相同 UUID",
                ),
                ("NCHAR(4)", "'ab'", "'ab  '"),
                ("NVARCHAR(30)", "'label'", "'label'"),
                ("VARBINARY(10)", "b'\\x00\\xff'", "相同 bytes"),
            ],
        ),
    }
    for identifier, (mode, values) in matrices.items():
        put(
            identifier,
            [
                scene(
                    sql_type + " 往返",
                    f"列类型 {sql_type}；输入 {value}",
                    "绑定插入模式专用类型表，读取该字段并对比。",
                    "返回 " + expected + "。",
                    mode,
                )
                for sql_type, value, expected in values
            ],
        )
    put(
        "KB-TYPE-042",
        [
            scene(
                sql_type + " 默认/NULL/重置",
                f"CAST($1 AS {sql_type})；输入 {value}",
                "读取值和 Python 类型及 NULL；基础标量先注册自定义 Codec 并验证返回标记，再按实际 sys 类型名重置并重查；域和复合类型验证默认重置。",
                "自定义基础标量先返回自定义标记，重置后恢复默认类型和值；域和复合类型默认重置不改变值；NULL 返回 None。",
                "sqlserver",
            )
            for sql_type, value in [
                ("SMALLINT", "-32768"),
                ("INT", "2147483647"),
                ("BIGINT", "9223372036854775807"),
                ("NUMERIC(20,4)", "Decimal('123456789.1250')"),
                ("REAL", "1.25"),
                ("FLOAT", "2.5"),
                ("TEXT", "'large text'"),
                ("NTEXT", "'中文类型测试'"),
                ("SYSNAME", "'object_name'"),
                ("IMAGE", "b'\\x00\\xffabc'"),
                ("XML", "'<root>value</root>'"),
            ]
        ],
    )

    for item in designs["KB-SA-009"]["scenarios"]:
        if "重建连接 PID 改变" in item["name"]:
            item["name"] = "连接探活重建与多主机回退"
            item["expected"] = (
                "重建连接 PID 改变；不可达首地址回退到有效地址；驱动与 Engine 模式一致；"
                "Oracle DATE 返回 datetime，其余模式返回 date。"
            )
        elif item["name"] == "连接探活重建与多主机回退":
            item["expected"] = (
                "重建连接 PID 改变；不可达首地址回退到有效地址；驱动与 Engine 模式一致；"
                "Oracle DATE 返回 datetime，其余模式返回 date。"
            )

    review_file = "tests/review/test_review_regressions.py::"
    related = {
        "KB-POOL-007": ["test_pool_wrong_live_connection_type_is_closed_on_server"],
        "KB-EXEC-028": ["test_routine_result_set_boundaries"],
        "KB-EXEC-052": ["test_routine_result_set_boundaries"],
        "KB-EXEC-057": ["test_routine_result_set_boundaries"],
        "KB-EXEC-034": ["test_batch_execution_interruptions_preserve_rows",
                        "test_batch_finalize_timeout_rolls_back_written_rows",
                        "test_batch_recovery_timeout_terminates_without_masking_error"],
        "KB-EXEC-042": ["test_transaction_start_failure_recovers_on_live_connection"],
        "KB-SA-009": ["test_engine_keeps_dialect_identity_and_rejects_mode_changes"],
        "KB-SA-013": ["test_sqlalchemy_high_precision_numeric_round_trip",
                      "test_sqlalchemy_native_time_and_uuid_round_trip"],
        "KB-SA-014": ["test_sqlalchemy_high_precision_numeric_round_trip",
                      "test_sqlalchemy_sqlserver_bit_and_uuid_bind_result_types"],
        "KB-SA-015": ["test_sqlalchemy_high_precision_numeric_round_trip",
                      "test_oracle_reflected_default_preserves_double_colon_literal"],
    }
    for identifier, functions in related.items():
        designs[identifier]["additional_sources"] = [review_file + f for f in functions]

    put("KB-SA-004", [
        scene("连接超时生效", "URL 设置连接超时 0.1 秒；握手服务不响应",
              "通过 SQLAlchemy 建立连接，核对超时及服务端收到连接。",
              "抛 TimeoutError，不建立可用数据库连接。"),
        scene("命令超时与恢复", "URL 设置命令超时 0.1 秒；执行 1 秒等待",
              "执行等待查询，捕获超时并回滚，再执行基础查询。",
              "抛 TimeoutError；回滚后查询返回 1。"),
        scene("缓存容量与有效期生效", "驱动缓存容量 2；有效期 0.2 秒；三条不同查询",
              "依次执行查询，再等待超过有效期。",
              "缓存只保留两条，首条被淘汰；有效期结束后缓存清空。"),
    ])
    put("KB-SA-010", [
        scene("带注释释放双层缓存", "两层均已缓存查询；释放命令后带行注释",
              "执行释放后直接重执行原查询，检查对象身份和关闭状态。",
              "驱动旧语句关闭，SQLAlchemy 缓存清空；重执行使用新语句且结果正确。"),
        scene("扩展协议拒绝释放与查询批次", "SQLAlchemy 同时提交释放命令和查询",
              "捕获准备阶段错误，核对旧缓存仍有效；回滚后重执行原查询。",
              "抛 ProgrammingError，释放命令未执行；两层缓存不误清理，后续查询正确。"),
    ])
    for identifier, mode in (("KB-EXEC-028", "oracle"),
                             ("KB-EXEC-052", "sqlserver"),
                             ("KB-EXEC-057", "mysql")):
        original = [s for s in designs[identifier]["scenarios"]
                    if s["name"] not in {"首结果集为空", "中间结果集为空",
                                          "末结果集为空", "全部结果集为空",
                                          "结果集列数不同", "结果集类型不同"}]
        boundaries = [
            ("首结果集为空", "空集、非空集"),
            ("中间结果集为空", "订单行、空集、金额行"),
            ("末结果集为空", "非空集、空集"),
            ("全部结果集为空", "空集、空集"),
            ("结果集列数不同", "一列结果、两列结果"),
            ("结果集类型不同", "整数和文本、整数和 Decimal"),
        ]
        put(identifier, original + [
            scene(name, MODE_NAMES[mode] + " 过程内依次返回" + inputs,
                  "分别通过直接行接口和预编译行接口调用；异常后执行基础查询。",
                  "抛 UnsupportedClientFeatureError，不合并业务行；后续查询返回 987。",
                  mode)
            for name, inputs in boundaries
        ])
    extra_scenes = {
        "KB-POOL-007": [scene(
            "错误连接类型的客户端与服务端清理", "回调先返回错误 Connection 子类，再返回正确子类",
            "获取连接，观察错误连接和服务端 PID，再次获取连接。",
            "首次抛 InterfaceError，错误连接关闭且会话消失；再次连接查询正常。")],
        "KB-EXEC-034": [scene(
            "批量执行中超时与取消", "SQL Server；三种批量 API；事务内外；已写入数据后等待",
            "触发超时或取消，查询表数据、事务状态，再提交外层事务。",
            "保留原异常，失败批次不留数据；外层原数据保留，连接可复用。", "sqlserver"),
            scene("事务收尾与恢复超时", "SQL Server；提交或释放保存点前超时；恢复阶段超时",
                  "核对数据回滚及异常身份，恢复失败时检查连接终止。",
                  "收尾超时撤销失败批次；恢复超时关闭连接，不覆盖原超时或取消异常。", "sqlserver")],
        "KB-EXEC-042": [scene(
            "事务启动失败后的状态恢复", "服务端拒绝 BEGIN 命令",
            "检查内部事务引用清空，再分别执行提交和回滚。",
            "启动失败不遗留事务状态；后续提交的数据保留，回滚的数据撤销。")],
        "KB-SA-009": [scene(
            "引擎重连模式一致性", "同一 Engine 先后连接不同兼容模式实例",
            "核对方言类身份；第二条连接必须拒绝并关闭，原连接继续查询。",
            "Engine 方言类不变；异模式连接拒绝且关闭，原连接查询正常。")],
    }
    for identifier, scenes in extra_scenes.items():
        names = {s['name'] for s in scenes}
        put(identifier, [s for s in designs[identifier]['scenarios']
                         if s['name'] not in names] + scenes)
    for identifier, mode in (("KB-SA-013", "mysql"), ("KB-SA-014", "sqlserver"),
                             ("KB-SA-015", "oracle")):
        precision = scene(
            "Decimal 精度及双向交叉读写",
            "NUMERIC(18,2)、(20,4)、(20,18)、(38,18)；包含大整数、小数尾数及负值",
            "执行单条插入、更新和批量插入；原生驱动与 SQLAlchemy 双向读写并反射列类型。",
            "所有返回值逐位一致且为 Decimal；列精度和小数位符合定义，无 float 中间转换。", mode)
        more = [precision]
        if mode == 'mysql':
            more.append(scene("TIME 双向交叉读写", "普通时间、零值、超过 24 小时、负时间、微秒及 NULL",
                              "SQLAlchemy 写入原生读取，再反向写入和读取。",
                              "时间值、正负号、时长和 Python 类型一致，不重复转换。", mode))
        elif mode == 'sqlserver':
            more.append(scene("BIT 与 UUID 双向交叉读写", "True、False 及 UUID 对象",
                              "经 SQLAlchemy 与原生驱动分别绑定并互读。",
                              "BIT 返回 bool，标识符返回 UUID；布尔值不转成 int，UUID 不重复解码。", mode))
        else:
            more.append(scene("默认值及约束表达式完整性", "含双冒号的字符串默认值、函数表达式和检查约束",
                              "反射列与约束，并实际插入默认值数据。",
                              "字面量与表达式未截断，默认值及约束的实际行为正确。", mode))
        names = {s['name'] for s in more}
        put(identifier, [s for s in designs[identifier]['scenarios']
                         if s['name'] not in names] + more)

    codec_review = {
        "KB-TYPE-009": (
            "Oracle 间隔自定义编解码器重置",
            "Oracle 日秒间隔；先设置自定义文本编解码器，再重置",
            "查询自定义结果，重置后再次查询并核对 Python 类型。",
            "自定义时返回标记元组；重置后返回等值 timedelta，"
            "保留日、时、分、秒及微秒。",
        ),
        "KB-TYPE-025": (
            "Oracle 间隔往返及事务",
            "Oracle 正、负、零、跨天及微秒日秒间隔；年月间隔；支持的隔离级别",
            "原生驱动与 SQLAlchemy 分别绑定并读取日秒间隔，"
            "执行时间运算和事务。",
            "日秒间隔返回等值 timedelta，正负号正确，小数秒超过六位截断；"
            "年月间隔仍返回字符串；负一微秒可参与运算；"
            "READ COMMITTED、SERIALIZABLE 事务正常。",
        ),
        "KB-TYPE-032": (
            "SQL Server 日期时间精度及时区",
            "SQL Server DATETIME2 与 DATETIMEOFFSET；"
            "一位、七位小数秒；正八小时、负五小时三十分及 UTC 偏移",
            "解码日期时间文本；实例提供 DATETIMEOFFSET 时绑定带时区值往返。",
            "不足六位的小数秒补齐，超过六位截断；DATETIME2 返回无时区 datetime；"
            "DATETIMEOFFSET 返回带时区 datetime，原偏移保留，UTC 的 Z 可解析。",
        ),
        "KB-TYPE-033": (
            "标量类型错误及无时区时间保护",
            "KES 整数、文本、二进制及负间隔；"
            "MySQL、SQL Server 无时区 TIME 绑定带时区 time",
            "执行合法转换和错误类型绑定，并核对异常。",
            "合法转换符合既有规则；文本和二进制错误类型明确拒绝；"
            "无时区 TIME 不接受带有效时区偏移的 time，不静默丢失偏移。",
        ),
        "KB-TYPE-035": (
            "日期解码一致性及时间边界",
            "纯日期及带时间后缀的日期文本；日期时间无穷值；"
            "错误元组形状及越界时间",
            "分别执行标量和元组编解码，比较日期结果并验证错误输入。",
            "两种日期解码均返回相同日期；无穷值与整数哨兵互转；"
            "非法形状、越界时间和非法日期文本明确报错。",
        ),
        "KB-TYPE-036": (
            "布尔、UUID、BIT 与货币类型边界",
            "SQL Server 大小写布尔文本、UUID 对象及标准／无连字符字符串；"
            "MySQL BIT 与 SQL Server 二进制的奇偶位十六进制；"
            "MONEY、SMALLMONEY 的正数、负数、零及最大值；"
            "C、英文、中文货币区域设置",
            "执行标量编解码；SQL Server 联库绑定 UUID 和货币值并读取；"
            "切换货币区域设置，核对数值及 Python 类型。",
            "布尔忽略大小写和首尾空白，非法文本报错；UUID 合法字符串可绑定，"
            "返回 UUID，非法字符串及错误类型报错；奇数位十六进制左补零后返回 bytes，"
            "非法字符报错；货币在三种区域设置下均精确返回 Decimal；负 BIT 被拒绝。",
        ),
        "KB-TYPE-038": (
            "动态 OID 及编解码器注册",
            "服务端实际 OID、模式标记、旧新类型目录；"
            "SQL Server 实例提供的 DATETIMEOFFSET",
            "按类型发现结果注册编解码器，核对别名和线路格式。",
            "使用实际 OID 注册，DATETIMEOFFSET 命中带时区编解码器；"
            "按目录选择别名；模式标记缺失时明确失败，不套用猜测 OID。",
        ),
    }
    for identifier, (name, inputs, action, expected) in codec_review.items():
        design = designs[identifier]
        mode = design["scenarios"][0].get("mode", "common")
        design["input"], design["action"] = inputs, action
        put(identifier, [scene(name, inputs, action, expected, mode)])

    # Keep one design scene for one concrete setup.  Several older entries
    # split the checks from the same execution into separate rows (for
    # example, value, Python type and connection recovery).  That duplicated
    # the plan without adding another input or operation.  Combine those
    # checks into one Rust-style "验证条件" while retaining every distinct
    # expectation.  The mode is part of the key so MySQL, Oracle and SQL
    # Server semantics are never merged accidentally.
    for design in designs.values():
        grouped = {}
        order = []
        for item in design.get("scenarios", []):
            key = (item["input"], item["action"], item.get("mode", "common"))
            if key not in grouped:
                grouped[key] = {
                    "name": [],
                    "expected": [],
                    "input": item["input"],
                    "action": item["action"],
                    "mode": item.get("mode", "common"),
                }
                order.append(key)
            current = grouped[key]
            if item["name"] not in current["name"]:
                current["name"].append(item["name"])
            expected = item["expected"].rstrip("。")
            if expected not in current["expected"]:
                current["expected"].append(expected)
        compact = []
        for key in order:
            item = grouped[key]
            compact.append(scene(
                "；".join(item["name"]),
                item["input"],
                item["action"],
                "；".join(item["expected"]) + "。",
                item["mode"],
            ))
        design["scenarios"] = compact
        design["expected_result"] = "；".join(
            item["expected"].rstrip("。").replace("；", "；")
            for item in compact
        )
    return designs


def main():
    manifest = json.loads((ROOT / "tests/kes/case_manifest.json").read_text())
    path = DOCS / "TEST_DESIGNS.json"
    designs = refine(json.loads(path.read_text()) if path.exists()
                     else extract_designs(manifest), manifest)
    (DOCS / "TEST_DESIGNS.json").write_text(
        json.dumps(designs, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"{len(designs)} points, {sum(len(d['scenarios']) for d in designs.values())} design scenes"
    )


if __name__ == "__main__":
    main()
