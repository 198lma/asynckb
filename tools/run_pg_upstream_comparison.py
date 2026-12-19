"""Compare upstream runtime tests against both drivers on one PostgreSQL server."""

import argparse
import ast
import asyncio
from collections import Counter
from datetime import date
import difflib
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]


def adapt_source(source):
    """Redirect imports and explicit object-name expectations, preserving SQL."""
    lines = source.splitlines(keepends=True)
    for node in sorted(ast.walk(ast.parse(source)),
                       key=lambda n: getattr(n, 'lineno', 0), reverse=True):
        replacement = None
        if isinstance(node, ast.Import):
            imports = []
            changed = False
            for alias in node.names:
                if alias.name == 'asyncpg':
                    imports.append('import asynckb as ' + (alias.asname or 'asyncpg'))
                    changed = True
                elif alias.name.startswith('asyncpg.'):
                    imports.append('import asynckb' + alias.name[len('asyncpg'):] +
                                   (' as ' + alias.asname if alias.asname else ''))
                    if not alias.asname:
                        imports.append('import asynckb as asyncpg')
                    changed = True
                else:
                    imports.append('import ' + ast.unparse(alias))
            if changed:
                replacement = imports
        elif isinstance(node, ast.ImportFrom) and node.module and (
                node.module == 'asyncpg' or node.module.startswith('asyncpg.')):
            replacement = ['from asynckb' + node.module[len('asyncpg'):] +
                           ' import ' + ', '.join(ast.unparse(a) for a in node.names)]
        if replacement is not None:
            indent = ' ' * node.col_offset
            lines[node.lineno - 1:node.end_lineno] = [
                indent + line + '\n' for line in replacement]
    adapted = ''.join(lines)
    lines = adapted.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    edits = []
    prefixes = ('cannot create ', 'record_class is expected ', '<asyncpg.',
                "'asyncpg\\.connection\\.Connection'")
    for token in tokenize.generate_tokens(io.StringIO(adapted).readline):
        if token.type == tokenize.STRING:
            try:
                value = ast.literal_eval(token.string)
            except (ValueError, SyntaxError):
                value = None
            if isinstance(value, str) and value.startswith(prefixes):
                start = offsets[token.start[0] - 1] + token.start[1]
                end = offsets[token.end[0] - 1] + token.end[1]
                edits.append((start, end, token.string.replace('asyncpg', 'asynckb')))
    for start, end, replacement in reversed(edits):
        adapted = adapted[:start] + replacement + adapted[end:]
    return adapted


def compare_results(baseline, adapted):
    return [
        {'test': name, 'asyncpg': baseline.get(name, 'not-collected'),
         'asynckb': adapted.get(name, 'not-collected')}
        for name in sorted(baseline.keys() | adapted.keys())
        if baseline.get(name) != adapted.get(name)
    ]


def read_results(path):
    records, counts, details, occurrences = {}, Counter(), [], Counter()
    for case in ET.parse(path).getroot().iter('testcase'):
        name = case.get('classname', '') + '::' + case.get('name', '')
        occurrences[name] += 1
        key = name + f"#{occurrences[name]}"
        outcome = 'passed'
        for kind, label in (('error', 'error'), ('failure', 'failed'),
                            ('skipped', 'skipped')):
            element = case.find(kind)
            if element is not None:
                outcome = label
                details.append({'test': key, 'outcome': outcome,
                                'message': element.get('message', ''),
                                'detail': element.text or ''})
                break
        records[key] = outcome
        counts[outcome] += 1
    return records, dict(counts), details


def stage_test_helpers(upstream, work):
    """Keep optional cluster helpers in the comparison subprocess only."""
    helpers = work / 'test_helpers'
    for name in ('cluster.py', '_testbase/__init__.py', '_testbase/fuzzer.py'):
        source = (upstream / 'asyncpg' / name).read_text(encoding='utf-8')
        target = helpers / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(adapt_source(source), encoding='utf-8')
    return ('import asynckb\n'
            f'asynckb.__path__.append({str(helpers)!r})\n')


async def run(args):
    import asyncpg
    import asynckb

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    admin = await asyncpg.connect(host=args.host, port=args.port,
                                  user=args.user, database='postgres')
    metadata = {
        'date': date.today().isoformat(), 'python': platform.python_version(),
        'platform': platform.platform(), 'server': await admin.fetchval('SELECT version()'),
        'server_system_identifier': await admin.fetchval(
            'SELECT system_identifier::text FROM pg_control_system()'),
        'host': args.host, 'port': args.port,
        'drivers': {m.__name__: {'version': m.__version__, 'file': m.__file__}
                    for m in (asyncpg, asynckb)},
        'method': 'Same managed PostgreSQL cluster, sequential execution; same upstream SQL '
                  'and functional assertions. Only imports and explicit renamed-object '
                  'namespace expectations are adjusted for asynckb.',
        'excluded': {'test__sourcecode.py': 'Lint/type-check tooling, not runtime behavior'},
    }
    results = {}
    provenance = {}
    try:
        with tempfile.TemporaryDirectory(prefix='asynckb-pg-compare-') as temp:
            for driver in ('asyncpg', 'asynckb'):
                work = Path(temp) / driver
                tests = work / 'tests'
                shutil.copytree(args.upstream / 'tests', tests,
                                ignore=shutil.ignore_patterns('__pycache__'))
                paths = sorted(tests.glob('test_*.py'))
                changes = []
                for path in paths:
                    if path.name in metadata['excluded']:
                        path.unlink()
                        continue
                    source = path.read_text(encoding='utf-8')
                    text = adapt_source(source) if driver == 'asynckb' else source
                    path.write_text(text, encoding='utf-8')
                    provenance.setdefault(path.name, {})[driver] = hashlib.sha256(
                        text.encode()).hexdigest()
                    if text != source:
                        changes.extend(difflib.unified_diff(
                            source.splitlines(True), text.splitlines(True),
                            fromfile='upstream/' + path.name, tofile='asynckb/' + path.name))
                if changes:
                    (output / 'namespace-adjustments.patch').write_text(
                        ''.join(changes), encoding='utf-8')
                # Upstream tests create auxiliary clusters and explicitly use postgres.
                # Supply the managed cluster without PGHOST's unmanaged-cluster switch.
                bootstrap = ''
                if driver == 'asynckb':
                    bootstrap = stage_test_helpers(args.upstream, work)
                bootstrap += (
                    f'import {driver}._testbase as tb\n'
                    f'from {driver}.cluster import Cluster\n'
                    f'tb._default_cluster = Cluster({str(args.data_dir.resolve())!r})\n'
                )
                (work / 'conftest.py').write_text(bootstrap, encoding='utf-8')
                env = {key: value for key, value in os.environ.items()
                       if not key.startswith('PG') or key == 'PGINSTALLATION'}
                env.update({
                       'ASYNCPG_VERSION': asyncpg.__version__ if driver == 'asyncpg'
                       else asynckb.__version__,
                       'PGVERSION': '14.25'})
                command = [sys.executable, '-m', 'pytest', str(tests),
                           '-c', str(args.upstream / 'pyproject.toml'),
                           '--rootdir', str(work), '-q', '--tb=short',
                           '-o', 'junit_family=legacy',
                           '--junitxml=' + str(output / (driver + '.xml'))]
                print('Running', driver, 'against', metadata['server'], flush=True)
                with (output / (driver + '.log')).open('w', encoding='utf-8') as log:
                    completed = await asyncio.to_thread(
                        subprocess.run, command, env=env, cwd=work,
                        stdout=log, stderr=subprocess.STDOUT, timeout=1800)
                records, counts, details = read_results(output / (driver + '.xml'))
                log_text = (output / (driver + '.log')).read_text()
                console = re.findall(r'^.*\b(?:passed|failed|skipped)\b.* in .*$',
                                     log_text, re.MULTILINE)
                results[driver] = {'returncode': completed.returncode, 'counts': counts,
                                   'records': records, 'details': details,
                                   'pytest_summary': console[-1] if console else ''}
                print(driver, results[driver]['pytest_summary'], counts, flush=True)
    finally:
        await admin.close()
    differences = compare_results(results['asyncpg']['records'], results['asynckb']['records'])
    metadata['files'] = provenance
    metadata['results'] = results
    metadata['differences'] = differences
    (output / 'comparison.json').write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Different outcomes:', len(differences), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=55432)
    parser.add_argument('--user', default='postgres')
    parser.add_argument('--data-dir', type=Path, required=True,
                        help='Disposable managed PostgreSQL data directory used by both drivers')
    asyncio.run(run(parser.parse_args()))


if __name__ == '__main__':
    main()
