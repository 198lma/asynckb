"""Run selected unchanged upstream assertions in disposable KES databases."""

import argparse
import ast
import asyncio
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

import asynckb

ROOT = Path(__file__).resolve().parents[1]
MODULES = (
    "execute",
    "prepare",
    "transaction",
    "record",
    "types",
    "utils",
    "exceptions",
)


def redirect_imports(source):
    lines = source.splitlines(keepends=True)
    for node in reversed(ast.parse(source).body):
        replacement = None
        if isinstance(node, ast.Import) and any(
            a.name == "asyncpg" for a in node.names
        ):
            aliases = [
                (
                    "asynckb as " + (a.asname or "asyncpg")
                    if a.name == "asyncpg"
                    else ast.unparse(a)
                )
                for a in node.names
            ]
            replacement = "import " + ", ".join(aliases)
        elif (
            isinstance(node, ast.ImportFrom)
            and node.module
            and (
                node.module == "asyncpg" or node.module.startswith("asyncpg.")
            )
        ):
            replacement = "from asynckb" + node.module[len("asyncpg") :]
            replacement += " import " + ", ".join(
                ast.unparse(a) for a in node.names
            )
        if replacement:
            lines[node.lineno - 1 : node.end_lineno] = [replacement + "\n"]
    return "".join(lines)


async def run(args):
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if not os.environ.get("ASYNCKB_KES_PASSWORD"):
        raise SystemExit("ASYNCKB_KES_PASSWORD is required")
    provenance = {}
    with tempfile.TemporaryDirectory(prefix="asynckb-native-") as tmp:
        tests = Path(tmp)
        for name in MODULES:
            path = args.upstream / "tests" / f"test_{name}.py"
            source = path.read_text(encoding="utf-8")
            adapted = redirect_imports(source)
            (tests / path.name).write_text(adapted, encoding="utf-8")
            provenance[path.name] = {
                "upstream_sha256": hashlib.sha256(
                    path.read_bytes()
                ).hexdigest(),
                "executed_sha256": hashlib.sha256(
                    adapted.encode()
                ).hexdigest(),
                "changes": "Only Python import paths; SQL and assertions unchanged",
            }
        (output / "source-provenance.json").write_text(
            json.dumps(provenance, indent=2) + "\n", encoding="utf-8"
        )
        for mode, port in (
            ("mysql", 54321),
            ("oracle", 54322),
            ("sqlserver", 54323),
        ):
            database = "kb_native_" + uuid.uuid4().hex[:12]
            admin = await asynckb.connect(
                host="127.0.0.1",
                port=port,
                user="system",
                database="master" if mode == "sqlserver" else "kingbase",
                password=os.environ["ASYNCKB_KES_PASSWORD"],
            )
            created = False
            try:
                await admin.execute(f'CREATE DATABASE "{database}"')
                created = True
                env = {
                    **os.environ,
                    "PGHOST": "127.0.0.1",
                    "PGPORT": str(port),
                    "PGUSER": "system",
                    "PGDATABASE": database,
                    "PGPASSWORD": os.environ["ASYNCKB_KES_PASSWORD"],
                    "PYTHONPATH": str(ROOT),
                }
                command = [
                    sys.executable,
                    "-m",
                    "pytest",
                    str(tests),
                    "-q",
                    "--tb=short",
                    "-o",
                    "junit_family=legacy",
                    f"--junitxml={output / (mode + '.xml')}",
                ]
                with (output / f"{mode}.log").open(
                    "w", encoding="utf-8"
                ) as log:
                    result = await asyncio.to_thread(
                        subprocess.run,
                        command,
                        env=env,
                        cwd=ROOT,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        timeout=600,
                    )
                print(
                    f"{mode}: pytest exit {result.returncode}; {output / (mode + '.log')}",
                    flush=True,
                )
            finally:
                if created:
                    await admin.execute(f'DROP DATABASE "{database}"')
                await admin.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
