import unittest


class UpstreamImportTests(unittest.TestCase):
    def test_only_imports_are_redirected(self):
        from tools.run_upstream_regression import redirect_imports

        source = (
            "import asyncpg\nfrom asyncpg.types import Range\n"
            'sql = "SELECT \'asyncpg\'"\nassert sql.endswith("asyncpg\'")\n'
        )
        expected = (
            "import asynckb as asyncpg\nfrom asynckb.types import Range\n"
            'sql = "SELECT \'asyncpg\'"\nassert sql.endswith("asyncpg\'")\n'
        )
        self.assertEqual(redirect_imports(source), expected)

    def test_existing_alias_is_preserved(self):
        from tools.run_upstream_regression import redirect_imports

        self.assertEqual(
            redirect_imports("import asyncpg as driver\n"),
            "import asynckb as driver\n",
        )


if __name__ == "__main__":
    unittest.main()
