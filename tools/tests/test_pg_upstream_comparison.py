import unittest


class PostgreSQLComparisonTests(unittest.TestCase):
    def test_redirects_nested_imports_without_changing_sql(self):
        from tools.run_pg_upstream_comparison import adapt_source

        original = (
            'import asyncpg\n'
            'import asyncpg.serverversion\n'
            'def load():\n'
            '    from asyncpg.protocol.protocol import BUILTIN_TYPE_OID_MAP\n'
            '    import asyncpg.protocol.record as record\n'
            '    return "SELECT \'asyncpg.Record\'", record\n'
        )
        adapted = adapt_source(original)
        self.assertIn('import asynckb as asyncpg\n', adapted)
        self.assertIn('import asynckb.serverversion\n', adapted)
        self.assertIn('    from asynckb.protocol.protocol import ', adapted)
        self.assertIn('    import asynckb.protocol.record as record', adapted)
        self.assertIn('"SELECT \'asyncpg.Record\'"', adapted)
        compile(adapted, '<adapted>', 'exec')

    def test_only_normalizes_object_namespace_expectations(self):
        from tools.run_pg_upstream_comparison import adapt_source

        original = (
            'expected = "cannot create \'asyncpg.protocol.record.Record\' instances"\n'
            'prefix = "<asyncpg.Transaction state:rolledback"\n'
            'value = 123.5\n'
            'sql = "SELECT 1::decimal, \'asyncpg\'"\n'
        )
        adapted = adapt_source(original)
        self.assertIn("'asynckb.protocol.record.Record' instances", adapted)
        self.assertIn('"<asynckb.Transaction state:rolledback"', adapted)
        self.assertIn('value = 123.5', adapted)
        self.assertIn('sql = "SELECT 1::decimal, \'asyncpg\'"', adapted)

    def test_comparison_detects_changed_results_and_missing_tests(self):
        from tools.run_pg_upstream_comparison import compare_results

        before = {'test_one': 'passed', 'test_two': 'skipped'}
        after = {'test_one': 'failed', 'test_extra': 'passed'}
        differences = compare_results(before, after)
        self.assertEqual(differences, [
            {'test': 'test_extra', 'asyncpg': 'not-collected', 'asynckb': 'passed'},
            {'test': 'test_one', 'asyncpg': 'passed', 'asynckb': 'failed'},
            {'test': 'test_two', 'asyncpg': 'skipped', 'asynckb': 'not-collected'},
        ])

    def test_preserves_continuations_and_redirects_escaped_namespace(self):
        from tools.run_pg_upstream_comparison import adapt_source

        original = (
            'value = \\\n    1\n'
            'expected = "\'asyncpg\\\\.connection\\\\.Connection\', got \'int\'"\n'
        )
        adapted = adapt_source(original)
        self.assertIn('value = \\\n    1\n', adapted)
        self.assertIn("asynckb\\\\.connection", adapted)
