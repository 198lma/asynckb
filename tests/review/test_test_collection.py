"""Platform-specific authentication helpers must not block test collection."""

import subprocess
import sys
import textwrap

import pytest


@pytest.mark.unit
@pytest.mark.parametrize("module", (
    "tests.kes.authentication.conftest",
    "tests.kes.authentication.test_external_authentication",
))
def test_authentication_modules_import_without_posix_helpers(module):
    script = textwrap.dedent("""\
        import importlib
        import importlib.abc
        import sys

        import pytest

        class WithoutPosixHelpers(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if fullname in {"fcntl", "pwd"}:
                    raise ModuleNotFoundError(
                        f"No module named {fullname!r}", name=fullname,
                    )

        for name in ("fcntl", "pwd"):
            sys.modules.pop(name, None)
        sys.meta_path.insert(0, WithoutPosixHelpers())
        importlib.import_module(sys.argv[1])
    """)
    result = subprocess.run(
        [sys.executable, "-c", script, module],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
