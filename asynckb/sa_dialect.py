"""Compatibility import for the SQLAlchemy dialect.

The implementation lives in :mod:`asynckb.dialects.sqlalchemy`.
"""

from .dialects.sqlalchemy import KESDialect_asynckb
from .dialects import sqlalchemy as _implementation


def __getattr__(name):
    return getattr(_implementation, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_implementation)))


__all__ = ['KESDialect_asynckb']
