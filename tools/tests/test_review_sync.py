"""Check repeated synchronization against copies of the document templates."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from docx import Document

from tools import apply_kes_test_review as review
from tools import fill_driver_test_xmind as xmind


def document_content(path):
    doc = Document(path)
    return (
        [(p.style.name, p.text) for p in doc.paragraphs],
        [[list(c.text for c in row.cells) for row in table.rows]
         for table in doc.tables],
        len(doc.inline_shapes),
    )


class ReviewSyncTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.docs = Path(temporary.name)
        for filename in (
            "asynckb驱动测试方案.docx",
            "asynckb驱动兼容性测试报告（按模板）.docx",
        ):
            shutil.copy2(review.DOCS / filename, self.docs / filename)
        self.cases = xmind.load_results()
        xmind.load_designs(self.cases)
        self.summary = json.loads(
            (review.DOCS / "CURRENT_SCOPE_RESULTS.json").read_text()
        )
        self.native = json.loads(xmind.PG_EVIDENCE.read_text())

    def test_report_sync_replaces_generated_sections_without_duplicates(self):
        path = self.docs / "asynckb驱动兼容性测试报告（按模板）.docx"
        with patch.object(review, "DOCS", self.docs):
            review.sync_report(self.cases, self.summary, self.native)
            before = document_content(path)
            review.sync_report(self.cases, self.summary, self.native)
        self.assertEqual(document_content(path), before)
        doc = Document(path)
        summaries = [p for p in doc.paragraphs
                     if p.text.startswith("原生 PostgreSQL 上游回归：")]
        self.assertEqual(len(summaries), 1)
        original = Document(
            review.DOCS / "asynckb驱动兼容性测试报告（按模板）.docx"
        )
        self.assertEqual(
            [[c.text for c in row.cells] for row in doc.tables[0].rows],
            [[c.text for c in row.cells] for row in original.tables[0].rows],
        )

    def test_plan_sync_preserves_template_fields_and_pg_case_mapping(self):
        path = self.docs / "asynckb驱动测试方案.docx"
        with patch.object(review, "DOCS", self.docs):
            review.sync_plan(self.cases, self.summary, self.native)
            before = document_content(path)
            review.sync_plan(self.cases, self.summary, self.native)
        self.assertEqual(document_content(path), before)
        doc = Document(path)
        original = Document(review.DOCS / "asynckb驱动测试方案.docx")
        for index in (0, 1):
            self.assertEqual(
                [[c.text for c in row.cells]
                 for row in doc.tables[index].rows],
                [[c.text for c in row.cells]
                 for row in original.tables[index].rows],
            )
        mapping = next(t for t in doc.tables
                       if t.rows[0].cells[0].text == "需求模块")
        mapping_text = "\n".join(c.text for row in mapping.rows
                                 for c in row.cells)
        self.assertIn("PG-CONN-001", mapping_text)
        self.assertIn("PG-CONN-002", mapping_text)
        self.assertIn("test_kes_pg_mode.py", mapping_text)
        pool_rows = [row for row in mapping.rows[1:]
                     if row.cells[0].text == "连接池"]
        self.assertTrue(pool_rows)
        self.assertTrue(all(row.cells[2].text == "共用" for row in pool_rows))
        type_rows = [row for row in mapping.rows[1:]
                     if row.cells[0].text == "数据类型、OID 与 Codec"]
        self.assertEqual(
            {row.cells[2].text for row in type_rows},
            {"共用", "MySQL", "Oracle", "SQL Server"},
        )

    def test_pg_cases_belong_to_their_own_xmind_test_package(self):
        with xmind.ZipFile(xmind.OUTPUT) as archive:
            root = json.loads(archive.read("content.json"))[0]["rootTopic"]

        def topic(title, nested=None):
            return xmind.clone_topic({"title": "template"}, title, nested)

        xmind.add_kes_pg_connection_scenario(root, topic)
        module = xmind.find_topic(
            xmind.find_topic(root, "功能测试"), "连接与兼容模式",
        )
        package = next((node for node in xmind.children(module)
                        if node["title"] == "用例包\ntest_kes_pg_mode.py"),
                       None)
        self.assertIsNotNone(package)
        self.assertIsNotNone(xmind.find_topic(
            package, "功能测试点 PG-CONN-001\n自动识别与基础查询",
        ))
        self.assertIsNotNone(xmind.find_topic(
            package, "功能测试点 PG-CONN-002\n显式模式不匹配",
        ))
        before = json.dumps(root, ensure_ascii=False)
        old_package = xmind.find_topic(
            module, "用例包\ntest_connection_initialization.py",
        )
        self.assertNotIn("PG-CONN-", json.dumps(old_package))
        xmind.add_kes_pg_connection_scenario(root, topic)
        # IDs may change during regeneration, but only one package may remain.
        self.assertEqual(sum(n["title"] == package["title"]
                             for n in xmind.children(module)), 1)
        self.assertEqual(before.count("PG-CONN-001"),
                         json.dumps(root).count("PG-CONN-001"))
