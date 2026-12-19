"""Collect and exercise binary dependencies inside each cibuildwheel target."""

import argparse
import hashlib
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def collect(wheel, output):
    version = wheel.name.split('-')[1]
    smoke = [sys.executable, '-I', Path(__file__).with_name('smoke_wheel.py'),
             version]
    subprocess.run(smoke, check=True)
    with ZipFile(wheel) as archive:
        for name in archive.namelist():
            if (name.endswith('/UPSTREAM.md') or name == 'asynckb/cluster.py'
                    or name.startswith(('asynckb/_testbase/', 'tests/'))):
                raise ValueError(f'Unexpected wheel member: {name}')

    # Resolve on the target interpreter so platform tags and markers match.
    target = output / 'offline' / wheel.stem
    pip = [sys.executable, '-m', 'pip']
    platforms = []
    if sys.platform == 'linux':
        arch = platform.machine()
        platforms = ['--platform', f'manylinux_2_17_{arch}',
                     '--platform', f'manylinux2014_{arch}']
    # Stage on the same filesystem and expose only complete, checked bundles.
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as staging:
        tmp = Path(staging) / 'wheels'
        subprocess.run([*pip, 'download', '--only-binary=:all:', *platforms,
                        '-d', tmp, f'{wheel}[alembic]'], check=True)
        files = list(tmp.glob('*.whl'))
        required = {'asynckb', 'greenlet', 'sqlalchemy', 'typing_extensions',
                    'alembic'}
        if sys.version_info < (3, 11):
            required.add('async_timeout')
        missing = required - {p.name.split('-')[0].lower() for p in files}
        if missing:
            raise RuntimeError(f'Missing offline wheels: {sorted(missing)}')
        install = [*pip, 'install', '--no-index', '--find-links', tmp]
        # Verify the smaller extra before Alembic can supply missing packages.
        subprocess.run([*install, f'{wheel}[sqlalchemy]'], check=True)
        subprocess.run([*smoke, '--sqlalchemy'], check=True)
        subprocess.run([*install, 'asynckb[alembic]'], check=True)
        subprocess.run([*pip, 'check'], check=True)
        lines = [f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n'
                 for p in sorted(files)]
        (tmp / 'SHA256SUMS').write_bytes(''.join(lines).encode('ascii'))
        tmp.rename(target)


if __name__ == '__main__':
    # cibuildwheel exports /output from the manylinux container to wheelhouse.
    default = (Path('/output') if sys.platform == 'linux'
               else Path(__file__).resolve().parents[1] / 'wheelhouse')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheel', type=Path)
    parser.add_argument('--output', type=Path, default=default)
    args = parser.parse_args()
    collect(args.wheel.resolve(), args.output)
