"""Check an installed driver in an isolated interpreter, without a database."""

import argparse
from importlib import metadata, util
from importlib.machinery import ExtensionFileLoader
from pathlib import Path


def smoke(version, sqlalchemy):
    import asynckb

    dist = metadata.distribution('asynckb')
    if dist.version != version or asynckb.__version__ != version:
        raise RuntimeError(f'Expected {version}, got distribution '
                           f'{dist.version} and module {asynckb.__version__}')
    installed = dist.locate_file('asynckb/__init__.py')
    if not Path(asynckb.__file__).samefile(installed):
        raise RuntimeError('Imported driver outside the installed wheel')
    for module in ('pgproto.pgproto', 'protocol.record', 'protocol.protocol'):
        spec = util.find_spec(f'asynckb.{module}')
        if not spec or not isinstance(spec.loader, ExtensionFileLoader):
            raise RuntimeError(f'Missing native extension: {module}')
    if not sqlalchemy:
        for name in ('sqlalchemy', 'greenlet', 'alembic'):
            if util.find_spec(name) is not None:
                raise RuntimeError(f'Unexpected dependency: {name}')
        print('Standalone driver imported:', asynckb.__version__)
        return

    import greenlet
    from sqlalchemy.dialects import registry
    from sqlalchemy.ext.asyncio import create_async_engine
    from asynckb.dialects.sqlalchemy import KESDialect_asynckb

    if registry.load('kingbase.asynckb') is not KESDialect_asynckb:
        raise RuntimeError('Incorrect SQLAlchemy entry point')
    engine = create_async_engine('kingbase+asynckb://localhost/test')
    if not isinstance(engine.dialect, KESDialect_asynckb):
        raise RuntimeError('Unexpected async engine dialect')
    print('Loaded', type(engine.dialect).__name__, 'greenlet',
          greenlet.__version__)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version')
    parser.add_argument('--sqlalchemy', action='store_true')
    args = parser.parse_args()
    smoke(args.version, args.sqlalchemy)
