"""The delivered plans must follow the code, template, and actual evidence."""

import json
from pathlib import Path
import re
import unittest
from zipfile import ZipFile

from docx import Document

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs/kes-testing"


def topics(node):
    yield node
    for group in node.get("children", {}).values():
        for child in group:
            yield from topics(child)


class ReviewArtifactTests(unittest.TestCase):
    def test_current_documents_do_not_reintroduce_old_results(self):
        summary = json.loads((DOCS / "CURRENT_SCOPE_RESULTS.json").read_text())
        for filename in (
            "asynckb驱动测试方案.docx",
            "asynckb驱动兼容性测试报告.docx",
            "asynckb驱动兼容性测试报告（按模板）.docx",
        ):
            doc = Document(DOCS / filename)
            text = "\n".join(
                [p.text for p in doc.paragraphs]
                + [c.text for t in doc.tables
                   for row in t.rows for c in row.cells]
            )
            with self.subTest(filename=filename):
                for stale in ("ProtocolError", "654 项通过", "6 项严格预期失败",
                              "6 项已知限制预期失败", "现行清单对应 660 项",
                              "151 点、660 项"):
                    self.assertFalse(stale in text, f"{filename}: {stale}")
        for filename in (
            "TEST_PLAN.md", "COVERAGE_MATRIX.md", "REVIEW_RESPONSE.md",
        ):
            text = (DOCS / filename).read_text()
            with self.subTest(filename=filename):
                self.assertIn(f"{summary['design_scenes']} 个设计场景", text)
                self.assertIn(summary["evidence"].rsplit("/", 1)[-1], text)
                self.assertNotIn("446 个设计场景", text)
                self.assertNotIn("654 通过", text)

    def test_multiset_designs_follow_current_rejection_checks(self):
        from tools import review_design_catalog as catalog

        designs = json.loads((DOCS / "TEST_DESIGNS.json").read_text())
        manifest = json.loads((ROOT / "tests/kes/case_manifest.json").read_text())
        # Check both the delivered catalog and a fresh synchronization.
        regenerated = catalog.refine(json.loads(json.dumps(designs)), manifest)
        for source in (designs, regenerated):
            for identifier in ("KB-PROTO-037", "KB-EXEC-049", "KB-EXEC-056"):
                for s in source[identifier]["scenarios"]:
                    if (identifier == "KB-PROTO-037"
                            and (s["name"] != "带参数双 SELECT"
                                 or s["mode"] != "sqlserver")):
                        continue
                    if (identifier == "KB-EXEC-049"
                            and s["name"].startswith("execute /")):
                        continue
                    with self.subTest(identifier=identifier, scene=s["name"]):
                        self.assertIn(
                            "UnsupportedClientFeatureError", s["expected"],
                        )
                        self.assertNotIn("严格预期失败", s["expected"])
                        self.assertNotIn("返回 [(", s["expected"])
                        self.assertNotIn("描述 1 列", s["expected"])

    def test_word_points_and_small_scenes_follow_catalog(self):
        manifest = json.loads(
            (ROOT / "tests/kes/case_manifest.json").read_text()
        )
        designs = json.loads((DOCS / "TEST_DESIGNS.json").read_text())
        doc = Document(DOCS / "asynckb驱动测试方案.docx")
        points = [
            p.text.split()[0]
            for p in doc.paragraphs
            if p.style.name == "Heading 4"
        ]
        expected = {c["id"] for c in manifest}
        self.assertEqual(set(points), expected)
        self.assertEqual(len(points), len(expected))
        self.assertEqual(set(designs), expected)
        conditions = 0
        in_point = False
        for paragraph in doc.paragraphs:
            if paragraph.style.name.startswith("Heading"):
                in_point = paragraph.style.name == "Heading 4"
            if in_point and paragraph.text.startswith("验证条件："):
                conditions += 1
        self.assertEqual(conditions, sum(len(c["scenarios"])
                                         for c in designs.values()))
        baseline = "\n".join(cell.text for row in doc.tables[2].rows for cell in row.cells)
        summary = json.loads((DOCS / "CURRENT_SCOPE_RESULTS.json").read_text())
        self.assertIn(f"{summary['nodes']} 个参数化执行节点", baseline)
        self.assertTrue(any(f"{summary['design_scenes']} 个设计场景" in p.text for p in doc.paragraphs))

    def test_xmind_has_no_flags_and_keeps_template_mapping(self):
        with ZipFile(DOCS / "asynckb驱动测试方案.xmind") as archive:
            sheets = json.loads(archive.read("content.json"))
        nodes = list(topics(sheets[0]["rootTopic"]))
        self.assertFalse(any(n.get("markers") for n in nodes))
        titles = [n.get("title", "") for n in nodes]
        for title in (
            "需求分析",
            "测试环境",
            "测试方案设计",
            "需求列表与用例对应",
        ):
            self.assertIn(title, titles)
        functions = next(n for n in nodes if n.get("title") == "功能测试")
        modules = functions["children"]["attached"]
        self.assertEqual(len(modules), 8)
        self.assertEqual(modules[-1]["title"], "非需求模块")
        self.assertIn("上游原生用例（原有功能回归）", titles)
        self.assertIn("Windows", titles)
        self.assertFalse(any("Windows" in s and "待执行" in s for s in titles))
        self.assertFalse(
            any("源码定位" in s or "参数化执行结果" in s for s in titles)
        )
        self.assertFalse(any(re.search(r"需求\d+ - 用例包", s)
                             for s in titles))
        def path_to(node, target, path=()):
            current = path + (node.get("title", ""),)
            if node.get("title", "").startswith(target):
                return current
            for child in node.get("children", {}).get("attached", []):
                found = path_to(child, target, current)
                if found:
                    return found
            return None

        point_path = path_to(functions, "KB-EXEC-056")
        self.assertIn("正常功能验证", point_path)
        expected = {
            c["id"]
            for c in json.loads(
                (ROOT / "tests/kes/case_manifest.json").read_text()
            )
        }
        ids = {
            m.group()
            for s in titles
            for m in re.finditer(r"KB-[A-Z]+-\d{3}", s)
            if re.match(r"KB-[A-Z]+-\d{3}\s", s)
        }
        self.assertEqual(ids, expected)

    def test_xmind_uses_rust_verification_pairs_without_extra_labels(self):
        with ZipFile(DOCS / "asynckb驱动测试方案.xmind") as archive:
            root = json.loads(archive.read("content.json"))[0]["rootTopic"]
        nodes = list(topics(root))
        titles = [node.get("title", "") for node in nodes]
        self.assertFalse(any(t.startswith(("测试场景", "功能测试点", "验证内容"))
                             for t in titles))
        for node in nodes:
            children = node.get("children", {}).get("attached", [])
            if node.get("title", "").startswith("用例包\n"):
                self.assertIn("接口测试", [c["title"] for c in children])
            if any(c.get("title") == "验证条件" for c in children):
                self.assertTrue(any(c["title"].startswith("验证\n")
                                    for c in children))

    def test_xmind_uses_approved_rust_layout_and_requirement_branches(self):
        with ZipFile(DOCS / "asynckb驱动测试方案.xmind") as archive:
            sheet = json.loads(archive.read("content.json"))[0]
        root = sheet["rootTopic"]
        self.assertEqual(root["structureClass"], "org.xmind.ui.map.unbalanced")
        self.assertEqual(root["extensions"], [{
            "provider": "org.xmind.ui.map.unbalanced",
            "content": [{"name": "right-number", "content": "1"}],
        }])
        branches = root["children"]["attached"]
        self.assertEqual([n["title"] for n in branches],
                         ["测试方案设计", "测试环境", "需求分析"])
        self.assertEqual([n["title"] for n in branches[2]["children"]["attached"]], [
            "原始需求", "需求分解表", "关联功能分析", "使用约束",
            "需求列表与用例对应", "测试重点分析",
        ])
        titles = [n.get("title", "") for n in topics(root)]
        self.assertFalse(any("rust-" in s.lower() or ".rs" in s for s in titles))

    def test_report_retains_template_and_includes_real_log_screenshots(self):
        path = DOCS / "asynckb驱动兼容性测试报告（按模板）.docx"
        doc = Document(path)
        self.assertEqual(
            [len(t.columns) for t in doc.tables], [6, 5, 5, 4, 7, 5, 5]
        )
        self.assertEqual(
            [p.text for p in doc.paragraphs if p.style.name == "Heading 1"],
            [
                "概述",
                "引用文档",
                "需求对照表",
                "测试描述",
                "测试结论",
                "测试范围",
                "测试过程",
                "统计与分析",
            ],
        )
        self.assertGreaterEqual(len(doc.inline_shapes), 2)
        text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("原生 PostgreSQL", text)
        self.assertIn("保存点", text)
        summary = json.loads((DOCS / "CURRENT_SCOPE_RESULTS.json").read_text())
        self.assertIn(f"{summary['outcomes']['passed']} 项通过、0 项已知限制预期失败", text)
        self.assertIn("308 项通过、4 项跳过、0 项失败", text)
        self.assertNotIn("696 项通过", text)
        self.assertNotIn("原生对照仍有文案、更名及数据库语义差异", text)


if __name__ == "__main__":
    unittest.main()
