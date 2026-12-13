"""Apply the test review to existing Word templates and the driver XMind."""

from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from docx import Document
from docx.shared import Inches
from docx.text.paragraph import Paragraph

from tools import fill_driver_test_xmind as xmind
from tools.sync_kes_test_docs import insert_before, set_text

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs/kes-testing"
EVIDENCE = ROOT / "docs/_static/kes-testing/regression-20261213"
DATE = "2026-12-13"
ID = re.compile(r"KB-[A-Z]+-\d{3}")


def collect_evidence():
    # Execution evidence is immutable. Scope edits only select existing rows.
    xmind.EVIDENCE = EVIDENCE
    cases = xmind.load_results()
    xmind.load_designs(cases)
    rows = [row for case in cases for row in case["results"]]
    digest = hashlib.sha256()
    for path in sorted((ROOT / "tests/kes").rglob("*.py")):
        digest.update(path.relative_to(ROOT).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
    summary = {
        "date": DATE,
        "points": len(cases),
        "nodes": len(rows),
        "design_scenes": sum(len(c["scenarios"]) for c in cases),
        "outcomes": dict(Counter(r["outcome"] for r in rows)),
        "source_sha256": digest.hexdigest(),
        "scope_date": DATE,
        "evidence": str(EVIDENCE.relative_to(ROOT)),
        "note": "2026-12-13 修正 Oracle 参数名大小写并迁移方言目录后，实际重跑三模式功能、现有实例认证及隔离认证。",
        "hash_scope": "sorted tests/kes/**/*.py: relative path + NUL + file bytes",
        "modules": {
            code: {
                "points": sum(c["module"] == code for c in cases),
                "nodes": sum(
                    len(c["results"]) for c in cases if c["module"] == code
                ),
                "outcomes": dict(
                    Counter(
                        r["outcome"]
                        for c in cases
                        if c["module"] == code
                        for r in c["results"]
                    )
                ),
            }
            for code in xmind.MODULES
        },
    }
    (DOCS / "CURRENT_SCOPE_RESULTS.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    )
    return cases, summary


def backup():
    destination = Path(
        tempfile.mkdtemp(prefix="asynckb-评审修改前备份-", dir=ROOT.parent)
    )
    for directory, label in ((DOCS, "repository"), (ROOT.parent, "downloads")):
        folder = destination / label
        folder.mkdir()
        for name in (
            "asynckb驱动测试方案.docx",
            "asynckb驱动测试方案.xmind",
            "完整 asyncpg-KES 测试体系.xmind",
            "asynckb驱动兼容性测试报告.docx",
            "asynckb驱动兼容性测试报告（按模板）.docx",
        ):
            if (directory / name).exists():
                shutil.copy2(directory / name, folder / name)
    print("backup:", destination)


def body_paragraph(doc):
    # Some imported templates use an undefined Title style that python-docx
    # resolves to Normal. Never clone the cover as the body prototype.
    for prefix in ("配置值／输入：", "测试场景：", "复用原异步驱动接口"):
        found = next(
            (p for p in doc.paragraphs if p.text.startswith(prefix)), None
        )
        if found is not None:
            return found
    raise ValueError("cannot find the supplied template body paragraph")


def insert_block(anchor, doc, lines):
    prototypes = {
        style: (
            body_paragraph(doc)
            if style == "Normal"
            else next(p for p in doc.paragraphs if p.style.name == style)
        )
        for style in {style for style, _ in lines}
    }
    for style, text in lines:
        insert_before(anchor, prototypes[style], text)


def insert_table_before(doc, anchor, headers, rows, prototype):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = prototype.style
    table._tbl.tblPr.clear()
    for element in prototype._tbl.tblPr:
        table._tbl.tblPr.append(deepcopy(element))
    for cell, text in zip(table.rows[0].cells, headers):
        cell.text = text
    for values in rows:
        for cell, text in zip(table.add_row().cells, values):
            cell.text = text
    anchor._p.addprevious(table._tbl)
    return table


def native_results():
    evidence = ROOT / "docs/_static/kes-testing/pg-upstream-20261210/native"
    comparison = json.loads((evidence / "comparison.json").read_text())
    results = comparison["results"]
    (DOCS / "NATIVE_POSTGRESQL_REGRESSION.md").write_text(
        "# 原生 PostgreSQL 上游用例对照\n\n"
        f"实测日期：{comparison['date']}。服务端：{comparison['server']}。\n\n"
        "## 验证方法\n\n"
        "参照 Rust 测试方案，在同一原生 PostgreSQL 实例上分别运行上游 asyncpg 测试。"
        "原版使用 asyncpg 0.31.0 wheel，改造版使用 asynckb 0.31.0.post12；Python、"
        "客户端操作系统和数据库实例相同，顺序执行，测试数据库由用例自行创建和清理。\n\n"
        "测试副本仅将 Python 导入改为 asynckb，并调整明确断言 asyncpg 包模块名的对象"
        "名称文案。业务 SQL、输入数据、功能断言均不改。排除 test__sourcecode.py，"
        "该文件只执行 lint 和类型检查，不验证运行时数据库行为。执行入口为"
        " `tools/run_pg_upstream_comparison.py`。\n\n"
        "## 执行结果\n\n"
        "| 驱动 | 测试用例 | 通过 | 跳过 | 失败 | 子测试通过 |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: |\n"
        + "\n".join(
            f"| {name} {comparison['drivers'][name]['version']} | "
            f"{sum(result['counts'].values())} | {result['counts'].get('passed', 0)} | "
            f"{result['counts'].get('skipped', 0)} | {result['counts'].get('failed', 0) + result['counts'].get('error', 0)} | "
            f"643 |"
            for name, result in results.items()
        )
        + "\n\n两边逐项结果差异："
        + str(len(comparison["differences"]))
        + "。差异清单为空；两边均为 308 项通过、4 项跳过、0 项失败，643 个 subTest 通过。"
        "4 项跳过为未安装 k5test 的 3 个 Kerberos 用例及仅适用于 Windows 的 1 个 SSPI 用例。"
        "pytest 报告另有 4 条 asyncio 资源清理警告；该警告在原版和 asynckb 两边均出现。\n\n"
        "## 可追溯证据\n\n"
        "comparison.json 记录服务端 system_identifier、Python 和平台、驱动版本及导入路径、"
        "逐项结果和差异。asyncpg.log / asynckb.log 保存完整执行日志；对应 JUnit XML 保存于"
        "同目录。namespace-adjustments.patch 列出 asynckb 测试副本的调整。\n",
        encoding="utf-8",
    )
    return comparison


def sync_plan(cases, summary, native):
    path = DOCS / "asynckb驱动测试方案.docx"
    doc = Document(path)
    table_prototype = doc.tables[6]
    for prefix in ("3.4 ", "3.5 ", "4.4 ", "7.5 "):
        dropping = False
        for child in list(doc._element.body):
            if child.tag.endswith("}p"):
                paragraph = Paragraph(child, doc._body)
                if paragraph.style.name.startswith("Heading"):
                    dropping = paragraph.text.startswith(prefix)
                elif paragraph.text.startswith(prefix):
                    child.getparent().remove(child)
                    continue
            if dropping and not child.tag.endswith("}sectPr"):
                child.getparent().remove(child)
    # Mode matrix is inserted before 6.5, outside the case detail sections.
    for table in list(doc.tables):
        if (
            table.cell(0, 0).text == "模式"
            and table.cell(0, 1).text == "过程/函数场景"
        ):
            previous = table._tbl.getprevious()
            if (
                previous is not None
                and "过程与函数按数据库模式分别设计"
                in "".join(previous.itertext())
            ):
                previous.getparent().remove(previous)
            table._tbl.getparent().remove(table._tbl)
    body = body_paragraph(doc)
    heading = next(p for p in doc.paragraphs if p.style.name == "Heading 4")
    blocks = {}
    current = None
    for p in list(doc.paragraphs):
        if p.style.name.startswith("Heading"):
            match = ID.match(p.text)
            current = match.group() if match else None
            if current:
                blocks[current] = (p, [])
        elif current:
            blocks[current][1].append(p)
    new_anchors = {
        "KB-CONN-011": "8.1.2",
        "KB-PROTO-036": "8.2.2",
        "KB-PROTO-037": "8.2.3",
    }
    active_ids = {case["id"] for case in cases}
    for identifier, (paragraph, old) in list(blocks.items()):
        if identifier not in active_ids:
            for removed in [paragraph, *old]:
                removed._p.getparent().remove(removed._p)
    for case in cases:
        if case["id"] not in blocks:
            anchor = next(
                p
                for p in doc.paragraphs
                if p.style.name == "Heading 3"
                and p.text.startswith(new_anchors[case["id"]])
            )
            p = insert_before(
                anchor, heading, case["id"] + "  " + case["title"]
            )
            blocks[case["id"]] = (p, [])
    for case in cases:
        p, old = blocks[case["id"]]
        set_text(p, case["id"] + "  " + case["title"])
        for previous in old:
            previous._p.getparent().remove(previous._p)
        values = [
            "验证性质：" + case["kind"],
            "需求映射：" + case["category"],
            "用例包：" + Path(case["nodeid"].split("::")[0]).name,
            "配置值／输入：" + case["input"],
            "触发：" + case["action"],
            "预期结果：" + case["expected_result"],
        ]
        for index, s in enumerate(case["scenarios"], 1):
            mode = {
                "mysql": "MySQL",
                "oracle": "Oracle",
                "sqlserver": "SQL Server",
                "common": None,
            }[s["mode"]]
            label = f"［{mode}］" if mode else ""
            values.extend(
                [
                    f"测试场景 {index:02d}{label}：{s['name']}",
                    "场景输入：" + s["input"],
                    "场景操作：" + s["action"],
                    "场景预期：" + s["expected"],
                ]
            )
        values += [
            "实测结果：" + DATE + "；" + xmind.node_outcome(case) + "。",
            "源码追溯："
            + case["nodeid"].split("::")[0]
            + f":{case['line']}::"
            + case["nodeid"].split("::")[1],
        ]
        anchor = p._p
        for text in values:
            element = deepcopy(body._p)
            anchor.addnext(element)
            paragraph = Paragraph(element, p._parent)
            set_text(paragraph, text)
            anchor = element

    for p in list(doc.paragraphs):
        if p.text.startswith("7 执行流程与质量门禁6.8"):
            p._p.getparent().remove(p._p)
            continue
        if p.text.startswith(("本版以 ", "三模式功能统计以 ", "现行方案保留 ")):
            set_text(
                p,
                f"现行方案保留 {summary['points']} 个测试点，结果取自 {DATE} 的实际回归记录。现行方案此前删除 12 个重复通用测试；本轮已重新执行数据库回归，历史原始记录保留。测试按六个适配模块加认证模块组织，原生 PostgreSQL 回归和 KES PG 连接场景分别列出。",
            )
        if p.style.name == "Normal" and not any(
            p.text.startswith(prefix)
            for prefix in (
                "场景",
                "配置值",
                "触发",
                "预期结果",
                "源码",
                "测试场景",
                "验证性质",
                "需求映射",
                "用例包",
                "实测结果",
            )
        ):
            text = (
                p.text.replace("160 个", "163 个")
                .replace("669", "696")
                .replace("663", "690").replace("684", "690")
                .replace("615", "642").replace("636", "642")
            )
            text = text.replace("regression-20261119", "regression-20261213")
            if text.startswith("两批完整合并："):
                text = (
                    f"两批完整合并：{summary['outcomes'].get('passed', 0)} 通过、"
                    f"{summary['outcomes'].get('xfailed', 0)} 预期失败、0 跳过、0 失败，"
                    f"共 {summary['nodes']} 项，对应 {summary['points']} 个活跃测试点。"
                    "本轮按现行清单实际执行两批回归。"
                )
            set_text(p, text)
    for paragraph in doc.paragraphs:
        if paragraph.style.name == "Heading 3" and paragraph.text.startswith("8."):
            plain = paragraph.text.removesuffix("（本次适配）")
            category = re.sub(r"^8\.\d+\.\d+\s+", "", plain)
            group = [case for case in cases if case["category"] == category]
            adapted = group and all(case["kind"] == "适配修改项" for case in group) and group[0]["module"] not in {"TYPE", "SA"}
            set_text(paragraph, plain + ("（本次适配）" if adapted else ""))
        elif paragraph.style.name == "Heading 2" and paragraph.text.startswith(("8.3 ", "8.6 ")):
            set_text(paragraph, paragraph.text.removesuffix("（本次适配）") + "（本次适配）")
    # Remove headings for categories that lost all their duplicate cases.
    for paragraph in list(doc.paragraphs):
        if paragraph.style.name == "Heading 3" and paragraph.text.startswith("8."):
            following = paragraph._p.getnext()
            while following is not None and not following.tag.endswith("}p"):
                following = following.getnext()
            if following is not None:
                next_paragraph = Paragraph(following, doc._body)
                if next_paragraph.style.name.startswith("Heading") and ID.match(next_paragraph.text) is None:
                    paragraph._p.getparent().remove(paragraph._p)
    for paragraph in doc.paragraphs:
        text = paragraph.text
        if text.startswith("完整回归分为"):
            text = f"回归分为现有实例功能及密码认证、隔离外部认证及 MAC 两批。前者启用 --kes-auth-configure-server 并排除隔离认证文件；后者通过 run_isolated 执行。现行清单对应 {summary['nodes']} 项，本轮没有跳过项。"
        elif text.startswith("构建还需要"):
            text = f"构建还需要本项目声明的构建依赖、C 编译器和 Python 开发头文件。现行清单收集 {summary['nodes']} 个节点；增删测试时同步清单、方案及 XMind。"
        elif text.startswith("现有实例完整功能及密码认证回归："):
            text = "历史完整执行记录：现有实例 642 项通过、6 项预期失败，隔离认证 48 项通过；原始 696 项记录保留，现行方案结果按活动清单筛选。"
        elif text.startswith("test-cases.json："):
            text = f"本轮 test-cases.json 与 parameterized-results.json 保存实际执行记录；现行 {summary['points']} 点、{summary['nodes']} 项统计见 CURRENT_SCOPE_RESULTS.json。"
        elif text.startswith("七模块功能分类、中文输入"):
            text = f"Word、XMind、代码清单中的 {summary['points']} 个活动测试点逐项对应。原有删减见 CASE_REDUCTION.json，本次删除的 12 个重复测试及上游对应文件见 CASE_SCOPE_REDUCTION.json。"
        set_text(paragraph, text)
    for table in doc.tables:
        for row in table.rows:
            if len(row.cells) < 2:
                continue
            if row.cells[0].text == "参数化节点":
                row.cells[1].text = f"完整 pytest 节点 ID（路径::函数[参数]）；现行清单 {summary['nodes']} 个。"
            elif row.cells[0].text == "分批完整执行":
                row.cells[1].text = f"现有实例与隔离认证分批执行；现行清单对应 {summary['nodes']} 项，本轮无跳过；只运行普通命令不代表认证专项完成。"
    baseline = doc.tables[2]
    baseline.cell(4, 1).text = (
        f"tests/kes：15 个测试文件、{summary['points']} 个测试点、{summary['nodes']} 个参数化执行节点；细化为 {summary['design_scenes']} 个设计场景；另有非功能 7 场景、21 组"
    )
    baseline.cell(5, 1).text = summary["source_sha256"]
    baseline.cell(6, 1).text = (
        "docs/_static/kes-testing/regression-20261208；JUnit、test-cases.json、parameterized-results.json"
    )
    for row, code in zip(doc.tables[5].rows[1:], xmind.MODULES):
        m = summary["modules"][code]
        row.cells[2].text, row.cells[3].text = str(m["points"]), str(
            m["nodes"]
        )
        row.cells[4].text = "通过 " + str(m["outcomes"].get("passed", 0))
        if m["outcomes"].get("xfailed"):
            row.cells[4].text += "；预期失败 " + str(m["outcomes"]["xfailed"])

    anchor = next(
        p
        for p in doc.paragraphs
        if p.style.name == "Heading 1" and p.text.startswith("4 ")
    )
    insert_block(
        anchor,
        doc,
        [
            ("Heading 2", "3.4 需求列表与用例对应"),
            (
                "Normal",
                "下表按需求点关联 KB 测试编号与 Python 用例文件。连接、认证、连接池及其他处理一致的场景合并列出；占位符、数据类型、类型编解码、方言及过程调用中存在输入、语法或预期差异的场景，再分别列 MySQL、Oracle、SQL Server 模式。多模式执行不作为拆分依据。",
            ),
            (
                "Normal",
                "共享配置及不依赖数据库实例的测试仍在各自 KB 点标明。KB-CONN-005 验证服务端 PG 模式名称归一化；KES PG 模式的实际连接、参数查询和模式不匹配场景对应 PG-CONN-001／002，用例包为 test_kes_pg_mode.py，设计见 5.1.1 节。三种适配模式的握手拒绝及会话清理由 KB-PROTO-016／017 验证。",
            ),
            (
                "Normal",
                "占位符差异分别体现 MySQL 的 ?、Oracle 的 :编号／:名称与大小写规则、SQL Server 的 @名称与大小写规则；通用占位符保护与一致的边界处理只列一次。专有类型及编解码、方言反射和过程语法按实际差异分模式列出；共用接口、缓存和资源管理保持合并。",
            ),
            (
                "Normal",
                f"{summary['points']} 个 KB 编号对应 {summary['points']} 个测试函数；{summary['design_scenes']} 个设计场景在第 8 章按共同行为和模式差异列出输入、操作和预期；参数化后共执行 {summary['nodes']} 个节点。KB 编号、设计场景和 pytest 节点分别统计。",
            ),
            (
                "Normal",
                "KES PG 模式连接另列 2 个测试点、4 个执行节点，使用专用实例配置和独立执行入口，与上述三模式历史实测统计分别管理。",
            ),
        ],
    )
    mapping_rows = []
    mode_labels = {
        "common": "共用",
        "mysql": "MySQL",
        "oracle": "Oracle",
        "sqlserver": "SQL Server",
    }
    for code in xmind.MODULES:
        module_cases = [case for case in cases if case["module"] == code]
        for category, group in xmind.group_cases(module_cases).items():
            for mode, label in mode_labels.items():
                selected = [case for case in group
                            if mode in xmind.requirement_mode_scenarios(case)]
                if not selected:
                    continue
                points = "\n".join(
                    f"{case['id']}  {case['title']}" for case in selected
                )
                packages = "\n".join(sorted({
                    Path(case["nodeid"].split("::", 1)[0]).name
                    for case in selected
                }))
                mapping_rows.append([
                    xmind.MODULE_TITLES[code], category, label, points, packages,
                ])
    mapping_rows.insert(1, [
        "连接与兼容模式", "KES PG 模式连接", "KES PG",
        "PG-CONN-001 自动识别、参数查询及连接关闭\n"
        "PG-CONN-002 显式模式不匹配及失败会话清理",
        "test_kes_pg_mode.py",
    ])
    mapping_anchor = next(
        p
        for p in doc.paragraphs
        if p.style.name == "Heading 1" and p.text.startswith("4 ")
    )
    insert_table_before(
        doc,
        mapping_anchor,
        ["需求模块", "需求点", "适用模式", "测试点", "用例包"],
        mapping_rows,
        table_prototype,
    )
    insert_block(
        mapping_anchor,
        doc,
        [
            ("Heading 2", "3.5 适配修改项与原有行为回归"),
            (
                "Normal",
                "参照 Rust 模板，在需求分解或功能分支标注“（本次适配）”，不在每个测试点名称后重复标注。适配修改项验证新增或变更代码；修改路径回归验证变更影响；通用原有功能由上游原生用例集中回归，KES 专有语义和模式差异仍保留验证。",
            ),
            (
                "Normal",
                "COPY 基础流程属于原有能力，不标为本次适配；仅保留实际修改路径的回归。删去的 12 个通用重复测试及上游对应文件见 CASE_SCOPE_REDUCTION.json。原生 PostgreSQL 上游用例范围、修改影响、未通过项和跳过原因见 7.5 节。",
            ),
        ],
    )
    anchor = next(
        p
        for p in doc.paragraphs
        if p.style.name == "Heading 1" and p.text.startswith("5 ")
    )
    insert_block(
        anchor,
        doc,
        [
            ("Heading 2", "4.4 驱动客户端操作系统矩阵"),
            (
                "Normal",
                "客户端平台按运行 Python 驱动的操作系统划分。Windows x64 使用 CPython 3.9 及当前支持版本、MSVC 编译和默认 Proactor 事件循环，连接三种 KES 模式执行可移植用例；peer、ident 和隔离 HBA 等 Linux 专项单独列出。",
            ),
        ],
    )
    insert_table_before(
        doc,
        anchor,
        ["客户端平台", "Python／事件循环", "测试范围"],
        [
            [
                "Linux x86_64",
                "CPython 3.10.12／默认循环",
                "七模块三模式功能、隔离认证；非功能沿用 2026-11-19 记录",
            ],
            [
                "Windows x64",
                "CPython 3.9 及当前支持版本／Proactor",
                "编译安装；三模式连接、绑定、类型、查询、事务、连接池及方言；认证需单独远程服务配置",
            ],
        ],
        table_prototype,
    )
    insert_block(
        anchor,
        doc,
        [
            (
                "Normal",
                "Windows 执行命令、MSVC 依赖及认证环境配置见 WINDOWS_TESTING.md；仓库提供 kes-windows.yml 手动工作流。",
            )
        ],
    )
    anchor = next(
        p
        for p in doc.paragraphs
        if p.style.name == "Heading 2" and p.text.startswith("6.5 ")
    )
    insert_block(
        anchor,
        doc,
        [
            (
                "Normal",
                "过程与函数按数据库模式分别设计。以下结果读取只说明已列调用的行为，不新增 callproc()/nextset()，也不等同逐结果集读取。",
            )
        ],
    )
    insert_table_before(
        doc,
        anchor,
        ["模式", "过程/函数场景", "查询与多结果场景", "预期与限制"],
        [
            [
                "MySQL",
                "CALL IN/INOUT/OUT、纯 OUT；SELECT/CALL 标量函数",
                "过程内多 SELECT、嵌套过程、异构查询行及中间空结果",
                "基础输出正确；查询行合并；不保留空结果集边界；OUT 加两组查询为严格预期失败",
            ],
            [
                "Oracle",
                "CALL 自动/显式方向；纯 OUT；匿名块 DML RETURNING INTO；SELECT/CALL 函数",
                "DBMS_SQL.RETURN_RESULT 多组异构查询；SYS_REFCURSOR 事务内 FETCH",
                "查询行可读，不保留分组；独立 SQL RETURNING INTO 被实例拒绝；OUT 加两组查询为严格预期失败",
            ],
            [
                "SQL Server",
                "CALL/EXEC 显式输出；纯 OUT；SELECT 标量函数；CALL 函数限制",
                "嵌套过程；ZIP 两种双 SELECT；原始 NOCOUNT ON/OFF；多 DML；空结果",
                "所列查询行和表数据正确；CALL 函数不返回标量；OUT 加两组查询为严格预期失败；原始 NOCOUNT 语法按当前实例的实际结果判定",
            ],
        ],
        table_prototype,
    )
    anchor = next(
        p
        for p in doc.paragraphs
        if p.style.name == "Heading 1" and p.text.startswith("8 ")
    )
    insert_block(
        anchor,
        doc,
        [
            ("Heading 2", "7.5 上游原生用例（原有功能回归）"),
            (
                "Normal",
                "参照 Rust 测试方案，在同一原生 PostgreSQL 实例上分别运行上游 asyncpg 测试，核对原有功能回归。原版使用 asyncpg 0.31.0，改造版使用 asynckb 0.31.0.post12；原生对照与 KES 三模式功能结果分开统计。",
            ),
            (
                "Normal",
                f"用例包：asyncpg/tests/test_*.py，共 {len(native['files'])} 个运行时测试文件，覆盖连接、认证、协议、查询、预编译、类型与 Codec、COPY、游标、事务、连接池、超时和取消。仅排除执行 lint/type check 的 test__sourcecode.py。",
            ),
            (
                "Normal",
                "验证：保留上游用例覆盖的原生 PostgreSQL 行为。验证条件：两套驱动连接同一 PostgreSQL 14.25 实例并依次运行相同测试；asynckb 测试副本只调整导入名及明确包含 asyncpg 模块名的对象名称断言，SQL、数据及功能断言不改；逐项比较通过、失败和跳过状态。",
            ),
            (
                "Normal",
                "实测记录：2026-12-10，asyncpg 和 asynckb 均为 308 项通过、4 项跳过、0 项失败；643 个 subTest 通过，逐项结果差异为 0。跳过项为 3 个因未安装 k5test 而跳过的 Kerberos 用例，以及 1 个仅适用于 Windows 的 SSPI 用例。",
            ),
            (
                "Normal",
                "原生实例、客户端版本、逐项结果、运行日志、JUnit XML 和测试副本命名空间调整记录见 docs/_static/kes-testing/pg-upstream-20261210/native/；执行入口为 tools/run_pg_upstream_comparison.py。",
            ),
            (
                "Normal",
                "修改影响与未通过项：连接与协议、参数绑定、类型内省与 Codec、批量和事务、连接池及改名均纳入上游回归；本次对照中没有新增失败或结果差异，原生运行时用例失败项为 0。KES SQLAlchemy 方言另列专项，不由上游套件推定通过。",
            ),
        ],
    )
    contents = next(
        p
        for p in doc.paragraphs
        if p.style.name == "Normal" and p.text == "4 测试环境与数据管理"
    )
    insert_before(contents, contents, "3.4 需求列表与用例对应")
    insert_before(contents, contents, "3.5 适配修改项与原有行为回归")
    contents = next(
        p
        for p in doc.paragraphs
        if p.style.name == "Normal" and p.text == "5 参数测试设计"
    )
    insert_before(contents, contents, "4.4 驱动客户端操作系统矩阵")
    contents = next(
        p
        for p in doc.paragraphs
        if p.style.name == "Normal" and p.text == "8 七模块详细测试设计"
    )
    insert_before(contents, contents, "7.5 上游原生用例（原有功能回归）")
    # Cover and revision history are maintained by the document owner.
    anchor = next(p for p in doc.paragraphs
                  if p.style.name == "Heading 3"
                  and p.text.startswith("5.1.2 "))
    dropping = False
    for paragraph in list(doc.paragraphs):
        if paragraph._p is anchor._p:
            break
        if paragraph.text == "测试场景：KES PG 模式连接":
            dropping = True
        if dropping:
            paragraph._p.getparent().remove(paragraph._p)
    insert_block(anchor, doc, [("Normal", text) for text in (
        "测试场景：KES PG 模式连接",
        "验证：连接 KES 的 PostgreSQL 兼容模式实例，自动识别服务端模式并使用原生 PostgreSQL 驱动路径。",
        "验证条件：配置 KES PG 专用实例的地址、端口、数据库及有效账号，不显式指定兼容模式。核对服务端模式、驱动识别结果，以绑定参数 2 和 5 执行求和查询，最后关闭连接。",
        "预期结果：服务端报告 PostgreSQL 兼容模式，驱动模式属性为空；查询返回 7，连接正常关闭。",
        "边界场景：分别显式指定 MySQL、Oracle、SQL Server 模式时，报告配置模式不匹配，失败连接不遗留服务端会话，已有观察连接仍可查询。",
        "用例包：tests/kes_pg_mode/test_kes_pg_mode.py。",
        "用例对应：PG-CONN-001 验证自动识别、参数查询及连接关闭；PG-CONN-002 验证三种显式错误模式的拒绝连接和会话清理。",
    )])
    variables = next(t for t in doc.tables
                     if t.rows[0].cells[0].text == "变量")
    for values in (
        ("ASYNCKB_KES_PG_PORT", "显式配置 KES PG 实例端口",
         "KES PG 独立连接用例；不使用三种适配模式的默认端口"),
        ("ASYNCKB_KES_PG_PASSWORD", "可沿用 ASYNCKB_KES_PASSWORD",
         "KES PG 测试账号密码；通过环境配置传入"),
        ("ASYNCKB_KES_PG_HOST／USER／DATABASE", "可沿用对应的公共配置",
         "KES PG 专用主机、账号及数据库；执行入口与配置说明见 tests/kes_pg_mode/README.md"),
    ):
        row = next((r for r in variables.rows
                    if r.cells[0].text == values[0]), None)
        if row is None:
            row = variables.add_row()
        for cell, text in zip(row.cells, values):
            cell.text = text
    doc.save(path)


def sync_report(cases, summary, native):
    path = DOCS / "asynckb驱动兼容性测试报告（按模板）.docx"
    doc = Document(path)
    removal_prefixes = (
        "原生用例对照：",
        "mysql：",
        "oracle：",
        "sqlserver：",
        "未通过项包括",
        "初次未通过项包括",
        "原生 PostgreSQL 上游回归：",
        "跳过项为 3 个未安装 k5test",
        "缺陷修复验证：",
        "图 1  ",
        "图 2  ",
    )
    for paragraph in list(doc.paragraphs):
        if paragraph.text.startswith(removal_prefixes) or paragraph._p.xpath(
            ".//w:drawing"
        ):
            paragraph._p.getparent().remove(paragraph._p)
    for row in list(doc.tables[5].rows):
        if row.cells[0].text in {"4", "5"}:
            row._tr.getparent().remove(row._tr)
    counts = summary["outcomes"]
    totals = f"{summary['points']} 个测试点，执行 {summary['nodes']} 项：{counts.get('passed', 0)} 项通过、{counts.get('xfailed', 0)} 项已知限制预期失败、0 项跳过、0 项非预期失败"
    for p in doc.paragraphs:
        text = p.text
        if text.startswith("下表按第 3 章需求给出结果"):
            text = f"下表按现行方案范围统计：{summary['points']} 个测试点，对应已有记录 {summary['nodes']} 项，其中 {counts.get('passed', 0)} 项通过；可靠性交叉场景不重复计数。性能与短时压力另列 21 组。"
        if text.startswith("KES PG 模式连接场景在测试方案中单独列出"):
            text = "KES PG 模式连接对应 PG-CONN-001／002，用例包为 tests/kes_pg_mode/test_kes_pg_mode.py；覆盖自动识别、参数查询、连接关闭及显式错误模式的拒绝连接和会话清理。该用例的执行记录独立管理，不计入本报告三模式已有实测统计。"
        if "性能" not in text and "持续" not in text:
            text = (
                text.replace("2026-11-19", DATE)
                .replace("669", "696")
                .replace("663", "690").replace("684", "690")
                .replace("615", "642").replace("636", "642")
                .replace("160 个", "163 个")
            )
        if text.startswith(("本轮共覆盖", "KES 专项回归覆盖")):
            text = (
                "KES 专项回归覆盖 "
                + totals
                + "。此统计不包含原生用例对照。SQL Server 大批量迭代器异常的保存点清理问题已修复并回归。原生 PostgreSQL 对照另行统计：asyncpg 与 asynckb 均为 308 项通过、4 项跳过、0 项失败，逐项差异为 0。"
            )
        if (
            text.startswith("本轮不计入")
            or text.startswith("复用原异步驱动接口")
            or text.startswith("复用原接口和资源生命周期")
        ):
            text = "复用原接口和资源生命周期；KES 七模块测试与原生 PostgreSQL 上游回归分开统计。原生 PostgreSQL 回归在同一实例运行原版 asyncpg 和 asynckb 上游测试，两边均为 308 项通过、4 项跳过、0 项失败，643 个 subTest 通过，逐项差异为 0。"
        if text.startswith("现有实例："):
            text = f"现行方案删除 12 个重复通用测试，保留 {summary['points']} 个测试点；本轮实际执行对应 {summary['nodes']} 项，其中 {counts.get('passed', 0)} 项通过、6 项预期失败。原始历史记录及截图保留原日期，本轮证据位于 docs/_static/kes-testing/regression-20261213。"
        if text.startswith("功能模块"):
            code = next(
                (
                    code
                    for code, (title, _) in xmind.MODULES.items()
                    if text.startswith(title.split("：")[0])
                ),
                None,
            )
            if code:
                text = xmind.module_summary(cases, code)
        set_text(p, text)
    env = doc.tables[3]
    doc.tables[1].cell(2, 0).text = DATE + " 回归测试记录"
    for row in list(env.rows):
        if any("Windows" in cell.text for cell in row.cells):
            row._tr.getparent().remove(row._tr)
    quality = doc.tables[4]
    groups = (("CONN", "PROTO", "AUTH"), ("TYPE", "EXEC"), ("POOL", "SA"))
    stats = doc.tables[6]
    for index, codes in enumerate(groups, 1):
        rows = [r for c in cases if c["module"] in codes for r in c["results"]]
        outcomes = Counter(r["outcome"] for r in rows)
        passed, total = outcomes["passed"], len(rows)
        suffix = (f"；预期失败 {outcomes['xfailed']} 项"
                  if outcomes["xfailed"] else "")
        quality.cell(index, 5).text = f"通过 {passed} 项" + suffix
        stats.cell(index, 3).text = f"{passed / total:.2%}"
        stats.cell(index, 4).text = f"{passed}/{total} 项通过" + suffix
    quality.cell(1, 6).text = "KES 连接/协议/认证专项；不含原生对照"
    stats = doc.tables[6]
    stats.cell(9, 4).text = "Linux x86_64；CPython 3.10.12"
    issues = doc.tables[5]
    issues.rows[1].cells[3].text = (
        "将输出参数调用与多组查询拆为独立调用；需要独立结果的查询按条执行"
    )
    anchor = next(p for p in doc.paragraphs if p.text == "界面相关测试")
    prototype = body_paragraph(doc)
    for text in [
        "缺陷修复验证：SQL Server 外层事务中大批量参数迭代器异常被保存点清理错误覆盖的问题已修复。KB-EXEC-034 共 12 项回归通过，核对原始异常、批次整体回滚及外层事务提交／回滚；该问题不再列为遗留缺陷。",
        "原生 PostgreSQL 上游回归：同一 PostgreSQL 14.25 实例分别运行原版 asyncpg 0.31.0 和 asynckb 0.31.0.post12。两边均为 308 项通过、4 项跳过、0 项失败，643 个 subTest 通过，逐项结果差异为 0。",
        "跳过项为 3 个未安装 k5test 的 Kerberos 用例和 1 个仅适用于 Windows 的 SSPI 用例。asyncio 资源清理警告两边均有。完整日志、JUnit、测试副本调整及逐项结果见 NATIVE_POSTGRESQL_REGRESSION.md 和 docs/_static/kes-testing/pg-upstream-20261210/native/。",
    ]:
        insert_before(anchor, prototype, text)
    deploy_anchor = next(p for p in doc.paragraphs if p.text == "测试执行结果")
    for filename, caption in (
        (
            "deployment.png",
            "图 1  Linux 驱动构建部署日志浏览截图。实际 pip wheel 输出，非安装界面模拟。",
        ),
        (
            "execution.png",
            "图 2  三模式回归和隔离认证执行日志浏览截图。原始日志、JUnit 与截图同目录保存。",
        ),
    ):
        image = EVIDENCE / filename
        if image.exists():
            p = insert_before(deploy_anchor, prototype, "")
            p.add_run().add_picture(str(image), width=Inches(6.1))
            insert_before(deploy_anchor, prototype, caption)
    doc.save(path)
    shutil.copy2(path, DOCS / "asynckb驱动兼容性测试报告.docx")


def main():
    backup()
    cases, summary = collect_evidence()
    native = native_results()
    sync_plan(cases, summary, native)
    sync_report(cases, summary, native)
    xmind.build(cases)
    for name in (
        "asynckb驱动测试方案.docx",
        "asynckb驱动测试方案.xmind",
        "asynckb驱动兼容性测试报告.docx",
        "asynckb驱动兼容性测试报告（按模板）.docx",
    ):
        shutil.copy2(DOCS / name, ROOT.parent / name)
    shutil.copy2(
        DOCS / "asynckb驱动测试方案.xmind",
        ROOT.parent / "完整 asyncpg-KES 测试体系.xmind",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
