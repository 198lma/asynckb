"""Verify the release matrix before producing the GitHub asset manifest."""

import argparse
import hashlib
from pathlib import Path


def write_checksums(dist, version, *, arm64=False):
    expected = set()
    arch = 'aarch64' if arm64 else 'x86_64'
    baseline = f'manylinux_2_17_{arch}'
    alias = f'manylinux2014_{arch}'
    for minor in range(9, 15):
        tag = f'cp3{minor}'
        prefix = f'asynckb-{version}-{tag}-{tag}-'
        if not arm64:
            expected.add(prefix + 'win_amd64.whl')
        expected.add(f'{prefix}{baseline}.{alias}.whl')

    wheels = []
    for path in sorted(dist.iterdir()):
        if path.name == 'SHA256SUMS':
            continue
        # auditwheel can write the equivalent tags in either order.
        key = path.name.replace(f'{alias}.{baseline}', f'{baseline}.{alias}')
        if key not in expected:
            raise ValueError(f'Unexpected or duplicate asset: {path.name}')
        expected.remove(key)
        wheels.append(path)
    if expected:
        raise ValueError(f'Missing release files: {sorted(expected)}')

    lines = [f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n'
             for p in wheels]
    (dist / 'SHA256SUMS').write_bytes(''.join(lines).encode('ascii'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dist', type=Path)
    parser.add_argument('version')
    parser.add_argument('--arm64', action='store_true')
    args = parser.parse_args()
    write_checksums(args.dist, args.version, arm64=args.arm64)
