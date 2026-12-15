"""Fill the supplied driver XMind template with concise test designs."""

from collections import Counter, defaultdict
from copy import deepcopy
import ast
import json
from pathlib import Path
import re
import uuid
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT.parent
TEMPLATE_XMIND = DOWNLOADS / "rust-kingbase驱动测试方案(1).xmind"
MANIFEST = ROOT / "tests/kes/case_manifest.json"
EVIDENCE = ROOT / "docs/_static/kes-testing/review-20261215"
PG_EVIDENCE = ROOT / "docs/_static/kes-testing/pg-upstream-20261210/native/comparison.json"
OUTPUT = ROOT / "docs/kes-testing/asynckb驱动测试方案.xmind"
WORD_PLAN = ROOT / "docs/kes-testing/asynckb驱动测试方案.docx"
DESIGNS = ROOT / "docs/kes-testing/TEST_DESIGNS.json"

MODULES = {
    "CONN": ("功能模块1 连接与兼容模式", "tests/kes/connection_initialization/"),
    "PROTO": ("功能模块2 协议自解析与异步调度", "tests/kes/protocol_and_async/"),
    "TYPE": ("功能模块3 数据类型、OID 与 Codec", "tests/kes/types_and_codecs/"),
    "EXEC": ("功能模块4 查询执行、事务与语句资源", "tests/kes/execution_transactions_statements/"),
    "POOL": ("功能模块5 连接池", "tests/kes/pool/"),
    "SA": ("功能模块6 SQLAlchemy 异步方言", "tests/kes/sqlalchemy_dialect/"),
    "AUTH": ("功能模块7 用户认证与 MAC 信息上传", "tests/kes/authentication/"),
}
MODULE_TITLES = {code: title.split(" ", 1)[1]
                 for code, (title, _) in MODULES.items()}
MODE_LABELS = {"mysql": "MySQL", "oracle": "Oracle", "sqlserver": "SQL Server"}
INTERFACES = {
    "CONN": ("asynckb", ["connect()、create_pool()、get_kes_mode()"]),
    "PROTO": ("Connection", ["execute()、fetch()、fetchrow()、fetchval()",
                             "copy_*()、add_listener()、remove_listener()"]),
    "TYPE": ("Connection / PreparedStatement", [
        "set_type_codec()、reset_type_codec()、reload_schema_state()",
        "get_parameters()、get_attributes()"]),
    "EXEC": ("Connection / PreparedStatement / Transaction", [
        "execute()、fetch()、fetchrow()、fetchval()、fetchmany()、executemany()",
        "prepare()、close()、cursor()", "transaction()、is_in_transaction()"]),
    "POOL": ("Pool", ["acquire()、release()、close()、expire_connections()",
                       "init / setup / reset 回调"]),
    "SA": ("SQLAlchemy AsyncEngine / AsyncConnection", [
        "kingbase+asynckb://", "connect()、execute()、begin()、run_sync()"]),
    "AUTH": ("asynckb", ["connect()、create_pool()", "密码、证书、外部身份及 MAC 上传"]),
}


def load_results():
    cases = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = json.loads((EVIDENCE / "parameterized-results.json").read_text(encoding="utf-8"))
    results = {row["nodeid"]: row for row in rows}
    if len(results) != len(rows):
        raise ValueError("duplicate result node IDs")
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("duplicate test point IDs")
    mapped = set()
    for case in cases:
        path, function = case["nodeid"].split("::")
        lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
        case["line"] = next(i for i, line in enumerate(lines, 1)
                            if line.startswith("def " + function + "(")
                            or line.startswith("async def " + function + "("))
        case["module"] = case["id"].split("-")[1]
        # Prefer the explicit case_id emitted by the result collector when a
        # test function was renamed after the execution evidence was saved;
        # retain nodeid matching for older evidence without case_id.
        case["results"] = [row for nodeid, row in results.items()
                           if row.get("case_id") == case["id"]
                           or nodeid == case["nodeid"]
                           or nodeid.startswith(case["nodeid"] + "[")]
        if not case["results"]:
            raise ValueError(f"missing result nodes for {case['id']}")
        mapped.update(row["nodeid"] for row in case["results"])
    retired_path = ROOT / "docs/kes-testing/CASE_SCOPE_REDUCTION.json"
    retired = (json.loads(retired_path.read_text(encoding="utf-8"))["removed"]
               if retired_path.exists() else [])
    retired_nodes = {
        nodeid for nodeid in results
        if any(nodeid == item["nodeid"]
               or nodeid.startswith(item["nodeid"] + "[") for item in retired)
    }
    unknown = set(results) - mapped - retired_nodes
    if unknown:
        raise ValueError(f"unmapped result nodes: {sorted(unknown)}")
    if any(row["outcome"] not in {"passed", "xfailed", "skipped", "failed", "error"}
           for row in rows):
        raise ValueError("unknown result outcome")
    return cases


def new_id():
    return str(uuid.uuid4())


def find_topic(topic, title):
    if topic.get("title") == title:
        return topic
    for child in topic.get("children", {}).get("attached", []):
        result = find_topic(child, title)
        if result is not None:
            return result
    return None


def children(topic):
    return topic.setdefault("children", {}).setdefault("attached", [])


def replace_children(topic, values):
    topic["children"] = {"attached": values}
    topic.pop("branch", None)


def clone_topic(prototype, title, nested=None, notes=None):
    result = deepcopy(prototype)
    result["id"] = new_id()
    result["title"] = title
    for field in ("children", "branch", "summaries", "notes", "position", "markers"):
        result.pop(field, None)
    if nested:
        result["children"] = {"attached": nested}
    if notes:
        result["notes"] = {"plain": {"content": notes}}
    return result


def remove_markers(value):
    """Template flags describe examples, not requirement coverage."""
    if isinstance(value, dict):
        value.pop("markers", None)
        for child in value.values():
            remove_markers(child)
    elif isinstance(value, list):
        for child in value:
            remove_markers(child)


def set_legend(root, text):
    root["notes"] = {"plain": {"content": text}}


def node_outcome(case):
    counts = Counter(row["outcome"] for row in case["results"])
    names = (("passed", "通过"), ("xfailed", "已知限制预期失败"),
             ("skipped", "跳过"), ("failed", "非预期失败"), ("error", "错误"))
    return "；".join(f"{label} {counts[key]}" for key, label in names if counts[key]) + \
        f"；执行 {len(case['results'])} 项"


def module_summary(cases, code):
    group = [case for case in cases if case["module"] == code]
    counts = Counter(row["outcome"] for case in group for row in case["results"])
    text = f"{MODULES[code][0]}：{len(group)} 个测试点，{sum(counts.values())} 个执行节点；通过 {counts['passed']}"
    if counts["xfailed"]:
        text += f"；预期失败 {counts['xfailed']}（不计功能通过）"
    return text + "。"


def load_designs(cases):
    """Reuse the reviewed Chinese inputs/expectations, not Python assertions."""
    if DESIGNS.exists():
        designs = json.loads(DESIGNS.read_text(encoding="utf-8"))
        if set(designs) != {case["id"] for case in cases}:
            raise ValueError("design catalog and active manifest differ")
        for case in cases:
            case.update(designs[case["id"]])
        return
    from docx import Document

    designs = {}
    current = None
    category = None
    for paragraph in Document(WORD_PLAN).paragraphs:
        text = paragraph.text
        if paragraph.style.name == "Heading 3" and text.startswith("8."):
            category = re.sub(r"^8\.\d+\.\d+\s+", "", text)
        if paragraph.style.name.startswith("Heading"):
            match = re.match(r"KB-[A-Z]+-\d{3}", text)
            current = match.group() if match else None
            if current:
                designs[current] = {"category": category}
        if current:
            for prefix, key in (("配置值／输入：", "input"), ("触发：", "action"),
                                ("预期结果：", "expected_result")):
                if text.startswith(prefix):
                    designs[current][key] = text[len(prefix):]
    for case in cases:
        design = designs.get(case["id"], {})
        if any(not design.get(key) for key in ("category", "input", "action", "expected_result")):
            raise ValueError(f"missing test design for {case['id']}")
        case.update(design)


def case_node(case, prototype):
    if case.get("scenarios"):
        grouped_scenes = {}
        for scene in case["scenarios"]:
            key = (scene["name"], scene["input"], scene.get("action", ""),
                   scene["expected"])
            if key not in grouped_scenes:
                grouped_scenes[key] = {"scene": scene, "modes": set()}
            grouped_scenes[key]["modes"].add(scene.get("mode", "common"))

        scenes_by_mode = defaultdict(list)
        for grouped in grouped_scenes.values():
            scene = dict(grouped["scene"])
            modes = grouped["modes"]
            if "common" in modes:
                mode = "common"
            elif len(modes) == 1:
                mode = next(iter(modes))
            else:
                ordered = [m for m in ("mysql", "oracle", "sqlserver") if m in modes]
                mode = "+".join(ordered)
            if mode != "common" and "+" not in mode:
                scenes_by_mode[mode].append(scene)
            else:
                if mode != "common":
                    labels = {"mysql": "MySQL", "oracle": "Oracle", "sqlserver": "SQL Server"}
                    applicability = "／".join(labels[m] for m in mode.split("+"))
                    scene["input"] = f"适用模式：{applicability}；" + scene["input"]
                scenes_by_mode["common"].append(scene)

        def make_scenes(values):
            nodes = []
            for scene in values:
                expected = scene["expected"]
                if case["id"] == "KB-PROTO-001":
                    expected = expected.replace(
                        "；不代表数据库执行失败。实际执行另见 KB-PROTO-037。", ""
                    )
                nodes.append(clone_topic(prototype,
                    scene['name'].split('；', 1)[0], nested=[
                        clone_topic(prototype, "验证\n" + expected),
                        clone_topic(prototype, "验证条件", nested=[
                            clone_topic(prototype,
                                        scene["input"] + "；" + scene["action"]
                                        + "；" + expected)])]))
            return nodes

        scenes = make_scenes(scenes_by_mode["common"])
        for mode, name in (("mysql", "MySQL 模式"), ("oracle", "Oracle 模式"),
                           ("sqlserver", "SQL Server 模式")):
            if scenes_by_mode[mode]:
                scenes.append(clone_topic(prototype, name,
                                          nested=make_scenes(scenes_by_mode[mode])))
        title = case["title"]
        if len(scenes_by_mode["common"]) == 1 and len(scenes) == 1:
            scenes = children(scenes[0])
        return clone_topic(prototype, f"{case['id']} {title}", nested=scenes)
    return clone_topic(prototype, f"{case['id']} {case['title']}", nested=[
        clone_topic(prototype, "验证\n" + case["expected_result"]),
        clone_topic(prototype, "验证条件", nested=[
            clone_topic(prototype, case["input"] + "；" + case["action"]
                        + "；" + case["expected_result"]),
        ]),
    ])


def group_cases(cases):
    groups = defaultdict(list)
    for case in cases:
        groups[case["category"]].append(case)
    return groups


def group_files(cases):
    groups = defaultdict(list)
    for case in cases:
        groups[case["nodeid"].split("::", 1)[0]].append(case)
    return dict(sorted(groups.items()))


def classification_label(kind):
    return {
        "适配修改项": "本次适配",
        "修改路径回归": "修改路径回归",
        "原有能力回归": "原有功能回归",
        "场景限制验证": "场景及限制验证",
    }.get(kind, kind)


def mapping_scenarios(case, prototype):
    """List scenario names under each mapped point, without execution detail."""
    filename = Path(case["nodeid"].split("::", 1)[0]).name

    def scenario_node(name):
        return clone_topic(prototype, name, nested=[
            clone_topic(prototype, filename),
        ])

    grouped = {}
    for scene in case.get("scenarios", []):
        key = (scene["name"], scene["input"], scene.get("action", ""),
               scene["expected"])
        if key not in grouped:
            grouped[key] = {"name": scene["name"], "modes": set()}
        grouped[key]["modes"].add(scene.get("mode", "common"))

    by_mode = defaultdict(list)
    for item in grouped.values():
        modes = item["modes"]
        if "common" in modes:
            mode = "common"
        else:
            ordered = [m for m in ("mysql", "oracle", "sqlserver") if m in modes]
            mode = "+".join(ordered)
        by_mode[mode].append(item["name"])

    nodes = [scenario_node(name) for name in by_mode["common"]]
    labels = {"mysql": "MySQL", "oracle": "Oracle", "sqlserver": "SQL Server"}
    for mode in ("mysql", "oracle", "sqlserver", "mysql+oracle",
                 "mysql+sqlserver", "oracle+sqlserver",
                 "mysql+oracle+sqlserver"):
        names = by_mode[mode]
        if names:
            if "+" in mode:
                label = "／".join(labels[item] for item in mode.split("+")) + " 模式"
            else:
                label = labels[mode] + " 模式"
            nodes.append(clone_topic(prototype, label, nested=[
                scenario_node(name) for name in names
            ]))
    return nodes


def case_mode_scenarios(case):
    """Use semantic differences, rather than execution modes, for grouping."""
    return requirement_mode_scenarios(case)


def requirement_mode_scenarios(case):
    """Split requirement mapping only where the design names mode differences."""
    scenes = case.get("scenarios", [])
    by_mode = defaultdict(list)
    for scene in scenes:
        by_mode[scene.get("mode", "common")].append(scene)
    if not scenes:
        result_modes = {
            mode
            for row in case["results"]
            for mode in ("mysql", "oracle", "sqlserver")
            if f"[{mode}" in row["nodeid"]
        }
        if len(result_modes) == 1:
            return {next(iter(result_modes)): scenes}
        return {"common": scenes}
    return dict(by_mode)


def package_topics(cases, requirement, point, leaf):
    packages = []
    for index, (path, file_cases) in enumerate(group_files(cases).items(), 1):
        branches = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        for case in file_cases:
            branches["正常功能验证"][case["category"]][
                case.get("kind", "功能验证")
            ].append(case)
        validations = []
        for validation, by_category in branches.items():
            categories = []
            for category, by_kind in by_category.items():
                title = category
                if (list(by_kind) == ["适配修改项"]
                        and file_cases[0]["module"] not in {"TYPE", "SA"}):
                    title += "（本次适配）"
                nested = [case_node(item, point)
                          for group in by_kind.values() for item in group]
                categories.append(clone_topic(leaf, title, nested=nested))
            validations.append(clone_topic(leaf, validation, nested=categories))
        class_name, signatures = INTERFACES[file_cases[0]["module"]]
        source = ROOT / path
        calls = {
            node.func.attr
            for node in ast.walk(ast.parse(source.read_text()))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
        } if source.exists() else set()
        methods = [name for signature in signatures
                   for name in signature.split("、")
                   if name.removesuffix("()") in calls]
        validations.append(clone_topic(leaf, "接口测试", nested=[
            clone_topic(leaf, class_name, nested=[
                clone_topic(leaf, method) for method in methods
            ]),
        ]))
        # A test file can cover several demand items.  The accepted driver
        # plan template places the test package directly under its module;
        # a synthetic sequential demand number here implies a false 1:1 map.
        packages.append(clone_topic(requirement,
            f"用例包\n{Path(path).name}", nested=[
                *validations]))
    return packages


def add_kes_pg_connection_scenario(root, topic):
    """Keep the dedicated KES PG connection cases in regenerated plans."""
    filename = "用例包\ntest_kes_pg_mode.py"

    def remove_previous(node):
        children(node)[:] = [
            child for child in children(node)
            if child.get("title") not in {"KES PG 模式连接", filename}
        ]
        for child in children(node):
            remove_previous(child)

    functions = find_topic(find_topic(root, "功能测试"), "连接与兼容模式")
    mapping = find_topic(
        find_topic(root, "需求列表与用例对应"), "连接与兼容模式",
    )
    remove_previous(functions)
    remove_previous(mapping)
    children(functions).append(topic(filename, [
        topic("正常功能验证", [
            topic("KES PG 模式连接", [
                topic("PG-CONN-001 自动识别与基础查询", [
                    topic("验证\n自动识别 KES PG 模式，绑定参数查询并关闭连接"),
                    topic("验证条件", [
                        topic("连接 KES PostgreSQL 兼容模式实例，不显式指定兼容模式；核对服务端模式、绑定参数查询结果并关闭连接"),
                        topic("预期结果：服务端报告 PostgreSQL 兼容模式，驱动模式属性为空；输入 2 和 5 返回 7，连接正常关闭"),
                    ]),
                ]),
                topic("PG-CONN-002 显式模式不匹配", [
                    topic("验证\n模式不匹配时拒绝连接并清理会话"),
                    topic("验证条件", [
                        topic("向 KES PG 实例分别显式指定 MySQL、Oracle、SQL Server 模式"),
                        topic("预期结果：报告模式不匹配；失败连接不遗留服务端会话，已有观察连接仍可查询"),
                    ]),
                ]),
            ]),
        ]),
        topic("接口测试", [topic("asynckb / Connection", [
            topic("connect()"), topic("get_kes_mode()"),
            topic("fetchval()"), topic("close()"),
        ])]),
    ]))
    category = find_topic(mapping, "模式识别与参数优先级")
    children(category).append(topic("KES PG 模式连接", [
        topic("PG-CONN-001 自动识别与基础查询", [topic("test_kes_pg_mode.py")]),
        topic("PG-CONN-002 显式模式不匹配", [topic("test_kes_pg_mode.py")]),
    ]))


def build(cases):
    load_designs(cases)
    with ZipFile(TEMPLATE_XMIND) as archive:
        entries = [(info, archive.read(info.filename)) for info in archive.infolist()]
        sheets = json.loads(archive.read("content.json"))
    sheet = sheets[0]
    remove_markers(sheets)
    root = sheet["rootTopic"]
    root["title"] = "asynckb 驱动测试方案"
    module = find_topic(root, "KingbaseES连接支持")
    requirement = find_topic(root, "连接地址与配置")
    point = find_topic(root, "kingbase:// 地址连接")
    leaf = find_topic(root, "验证条件")
    package = find_topic(root, "用例包\nkingbase_{mode}_connection_test.rs")
    assert all((module, requirement, point, leaf, package))

    def topic(title, nested=None, prototype=leaf):
        return clone_topic(prototype, title, nested=nested)

    requirements, mappings, designs = [], [], []
    for code in MODULES:
        module_cases = [case for case in cases if case["module"] == code]
        grouped = group_cases(module_cases)
        # The accepted Rust plan labels demand/function branches, not every ID.
        module_title = MODULE_TITLES[code] + (
            "（本次适配）" if code in {"TYPE", "SA"} else ""
        )
        demand_topics = []
        for category, group in grouped.items():
            kinds = list(dict.fromkeys(case.get("kind", "功能验证")
                                      for case in group))
            adapted = kinds == ["适配修改项"] and code not in {"TYPE", "SA"}
            title = category + ("（本次适配）" if adapted else "")
            details = [topic("本次适配" if kind == "适配修改项" else kind)
                       for kind in kinds] if len(kinds) > 1 else []
            if kinds == ["修改路径回归"]:
                details = [topic("修改路径回归")]
            elif kinds == ["原有能力回归"]:
                details = [topic("原有功能回归")]
            elif kinds == ["场景限制验证"]:
                details = [topic("场景及限制验证")]
            demand_topics.append(topic(title, details, requirement))
        requirements.append(topic(module_title, demand_topics, module))
        by_category = []
        for category, group in grouped.items():
            point_topics = []
            for case in group:
                filenames = list(dict.fromkeys(
                    Path(source.split('::')[0]).name
                    for source in [case['nodeid'],
                                   *case.get('additional_sources', [])]
                ))
                mode_nodes = []
                for mode in requirement_mode_scenarios(case):
                    files = [topic(filename) for filename in filenames]
                    if mode == "common":
                        mode_nodes.extend(files)
                    else:
                        mode_nodes.append(topic(MODE_LABELS[mode], files))
                point_topics.append(topic(
                    f"{case['id']} {case['title']}",
                    mode_nodes,
                    requirement,
                ))
            if point_topics:
                by_category.append(topic(category, point_topics, requirement))
        mappings.append(topic(MODULE_TITLES[code], by_category, module))
        groups = package_topics(module_cases, requirement, point, leaf)
        designs.append(topic(module_title, groups, module))

    replace_children(find_topic(root, "需求分解表"), requirements)
    replace_children(find_topic(root, "需求列表与用例对应"), mappings)
    replace_children(find_topic(root, "功能测试"), designs)
    add_kes_pg_connection_scenario(root, topic)
    focus = find_topic(root, "测试重点分析")
    replace_children(focus, [
        topic("核对连接身份、兼容模式和参数优先级，覆盖错误参数及连接恢复"),
        topic("占位符按模式验证 CALL／EXEC、表达式、具名复用、大小写、注释保护及多语句边界"),
        topic("类型读写核对实际 OID、返回值、Python 类型、精度、NULL 和越界错误"),
        topic("查询、事务、连接池及方言核对数据、状态与资源恢复；COPY 按原有能力回归"),
        topic("组合业务流串联连接识别、池重建、占位符、专有类型、事务和缓存释放，逐步核对数据、类型、状态与连接复用"),
        topic("认证核对实际挑战、拒绝与恢复；MAC 按信息上传和服务端规则验证"),
        topic("上游用例保留原 SQL 和断言，逐项记录通过、失败及修改影响"),
    ])
    replace_children(find_topic(root, "原始需求"), [
        topic("适配目标", [topic("提供独立发行的 asynckb 异步驱动，支持 Python 3.9 及以上版本")]),
        topic("适配范围", [topic("一套代码兼容 KES Oracle、MySQL、SQL Server，覆盖六个适配模块和用户认证")]),
        topic("复用与范围边界", [topic("复用 asyncpg 查询、事务和异步接口；存储过程、函数和多结果集仅要求场景调研、完整测试及结果说明，不要求专项适配")]),
    ])
    replace_children(find_topic(root, "关联功能分析"), [
        topic("连接识别的模式决定占位符、类型 OID、Codec 和事务语法"),
        topic("预编译、批量查询、连接池和 SQLAlchemy 方言共用协议及类型适配"),
        topic("过程、函数和 DML 输出绑定共用参数方向机制；多结果集场景归入查询执行"),
    ])
    replace_children(find_topic(root, "驱动限制"), [
        topic("Python >=3.9；独立包名及导入名为 asynckb"),
        topic("过程及多结果集以场景覆盖、实测结果及限制说明验收；不要求新增 nextset() 或分组读取接口"),
        topic("PAM、BSD 及国密不列为本轮已验证能力"),
    ])
    replace_children(find_topic(root, "功能测试环境"), [
        topic("Linux", [topic("x86_64；CPython 3.10.12；asynckb 0.31.0.post12")]),
        topic("数据库环境", [
            topic("MySQL：V009R003C018；127.0.0.1:54321；test"),
            topic("Oracle：V009R002C016；127.0.0.1:54322；test"),
            topic("SQL Server：V009R004C019；127.0.0.1:54323；test")]),
        topic("Windows", [
            topic("x64；CPython 3.9 及当前支持版本；MSVC 编译独立 asynckb 包"),
            topic("默认 Proactor 事件循环；远程连接三套 KES 实例"),
            topic("执行七模块的可移植用例；peer/ident/隔离 HBA 等 Linux 专项不外推"),
            topic("Windows 安装、执行命令及环境配置见 WINDOWS_TESTING.md")])
    ])
    children(find_topic(root, "测试环境")).append(topic("非功能测试环境", [
        topic("同功能测试环境；本机 TCP、无 TLS；池上限 8，最多 32 个任务")
    ]))
    children(find_topic(root, "测试环境")).append(topic("原生功能回归环境", [
        topic("原生 PostgreSQL 14.25；127.0.0.1:55432；Linux x86_64；CPython 3.10.12"),
        topic("原版 asyncpg 0.31.0 wheel 与工作区 asynckb 0.31.0.post12；同一临时集群，依次运行")
    ]))
    pg = json.loads(PG_EVIDENCE.read_text(encoding="utf-8"))
    pg_result = pg["results"]
    pg_summary = (
        "2026-12-10：原版 asyncpg 和 asynckb 均执行上游运行时用例；"
        f"asyncpg {pg_result['asyncpg']['pytest_summary']}；"
        f"asynckb {pg_result['asynckb']['pytest_summary']}；"
        f"逐项差异 {len(pg['differences'])}。"
    )
    upstream = topic("上游原生用例（原有功能回归）", [
        topic("验证\n保留上游用例覆盖的原生 PostgreSQL 行为"),
        topic("验证条件", [
            topic("在同一原生 PostgreSQL 14.25 实例和相同 Python 环境，分别用 asyncpg 0.31.0 与 asynckb 运行相同的 22 个上游运行时测试文件；仅改导入名和明确包含包名的对象名称断言，SQL、数据及功能断言不变"),
            topic("比较逐项通过、失败和忽略状态，核对连接、协议、类型和 Codec、查询、事务、COPY、连接池、超时及取消等原有行为"),
        ]),
        topic("实测记录", [
            topic(pg_summary),
            topic("修改影响：上游对照结果一致；没有新增失败，原生运行时用例失败项为 0。3 个 Kerberos 用例缺少 k5test、1 个 SSPI 用例为 Windows 专用，两边均按相同条件忽略"),
            topic("运行日志和逐项结果见 NATIVE_POSTGRESQL_REGRESSION.md；原始证据见 pg-upstream-20261210/native/")
        ]),
    ])
    children(find_topic(root, "功能测试")).append(topic("非需求模块", [upstream]))
    perf = []
    for index, (name, inputs, expected) in enumerate((
        ("单连接查询，关闭缓存", "statement_cache_size=0，持续 10 秒。", "查询返回值正确，执行错误为 0；记录吞吐和分位时延。"),
        ("单连接查询，开启缓存", "statement_cache_size=100，预热 100 次，持续 10 秒。", "查询返回值正确，执行错误为 0；记录吞吐和分位时延。"),
        ("连接池单任务查询", "池上限 8，1 个任务，持续 10 秒。", "查询成功，连接正确归还；记录吞吐和分位时延。"),
        ("连接池等容量并发", "池上限 8，8 个任务，持续 10 秒。", "并发查询返回正确，无执行错误，连接归还。"),
        ("连接池超容量并发", "池上限 8，32 个任务，持续 10 秒。", "查询等待空闲连接后正常完成，池容量不超限，超时后可恢复。"),
        ("持续并发查询", "池上限 8，32 个任务，持续 120 秒。", "执行错误为 0，负载后连接可复用；关闭后无测试会话及测试表残留。"),
        ("并发事务提交与回滚", "池上限 8，32 个任务，持续 10 秒，混合提交与回滚。", "逐行核对主键、文本及 Decimal 与提交记录一致，无重复、丢失和错写；回滚数据不落表，连接池及测试对象正确清理。"),
    ), 1):
        perf.append(topic(f"PERF-{index:03d} {name}", [
            topic("验证\n" + expected),
            topic("验证条件", [topic("三模式分别执行；" + inputs + expected)])
        ], point))
    design_branch = find_topic(root, "测试方案设计")
    children(design_branch).append(topic("非功能测试", [
        topic("性能与短时压力", [topic("用例包\nrun_kes_performance.py", [
            topic("正常功能验证", perf),
            topic("接口测试", [topic("asynckb / Pool / Transaction", [
                topic("connect()"), topic("create_pool()"),
                topic("fetchrow()"), topic("transaction()"),
                topic("commit()"), topic("rollback()"),
            ])]),
        ])])
    ]))
    replace_children(root, [
        design_branch,
        find_topic(root, "测试环境"),
        find_topic(root, "需求分析"),
    ])
    sheet["title"] = root["title"]
    sheet["revisionId"] = new_id()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(OUTPUT, "w") as output:
        for info, data in entries:
            if info.filename.startswith("Thumbnails/"):
                continue
            if info.filename == "content.json":
                data = json.dumps(sheets, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            output.writestr(info, data)
    print(OUTPUT)


def main():
    build(load_results())


if __name__ == "__main__":
    main()
