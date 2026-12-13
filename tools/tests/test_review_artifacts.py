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
        self.assertEqual(
            sum(p.text.startswith("场景预期：") for p in doc.paragraphs),
            sum(len(c["scenarios"]) for c in designs.values()),
        )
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

        point_path = path_to(sheets[0]["rootTopic"],
                             "功能测试点 KB-EXEC-056")
        self.assertIn("错误及边界验证", point_path)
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
            if s.startswith("功能测试点 ")
        }
        self.assertEqual(ids, expected)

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
        self.assertIn(f"{summary['outcomes']['passed']} 项通过、6 项已知限制预期失败", text)
        self.assertIn("308 项通过、4 项跳过、0 项失败", text)
        self.assertNotIn("696 项通过", text)
        self.assertNotIn("原生对照仍有文案、更名及数据库语义差异", text)


if __name__ == "__main__":
    unittest.main()
