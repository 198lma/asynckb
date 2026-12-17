<!-- Modified for asynckb: independent distribution and KES compatibility. -->

# Changelog

All notable changes to `asynckb` are documented in this file.

## 1.0.0 (unreleased)

- Adopt independent version 1.0.0 and move distribution metadata, extras
  and the SQLAlchemy entry point to the PEP 621 project table.
- Check installed wheels in isolation, verify the dialect and inspect
  distribution contents. Provide separate offline bundles with checksums.
- Add manual, tag-only Trusted Publishing and optional Linux ARM64 builds.

- Build 12 KES driver wheels for CPython 3.9 through 3.14 on Linux x86_64
  (glibc 2.17) and Windows AMD64. Verify the matrix before release.
- Include SQLAlchemy asyncio dependencies in both integration extras and
  collect offline wheels separately for each target.
- Remove the standalone PG test suite, cluster helpers and legacy assets
  from the distribution.
- Defer POSIX-only authentication test imports until the relevant local
  authentication scenario runs, allowing Windows to collect the unit suite.
- Restrict the optional SQLAlchemy integration to `>=2.0,<2.1`, matching the
  validated dialect API. SQLAlchemy 2.1 removed the fallback adapter and
  installing it previously prevented the KES dialect from importing. Apply
  the same range to CI and documented installation commands.
- Fix KES text codec boundaries: odd-length hexadecimal BIT/binary values,
  mixed-case SQL Server booleans, DATE values with a time suffix, and
  fractional seconds followed by a timezone offset or `Z` on Python 3.9+.
- Reject timezone-aware `datetime.time` parameters for timezone-naive KES
  TIME columns. Accept validated UUID strings for SQL Server UNIQUEIDENTIFIER.
- Discover SQL Server `sys.datetimeoffset` when provided by the server and
  encode/decode timezone-aware `datetime.datetime` values, preserving offsets.
  Fractional seconds beyond Python's six digits are truncated, not rounded.
- **Return type change:** Oracle `INTERVAL DAY TO SECOND` (`sys.dsinterval`)
  now returns `datetime.timedelta` instead of `str`, matching its timedelta
  input and SQLAlchemy's native Oracle INTERVAL type. Positive and negative
  intervals are decoded without float conversion; sub-microsecond digits are
  truncated. `INTERVAL YEAR TO MONTH` still returns `str`. Applications needing
  the old DAY TO SECOND text can register a text codec with `decoder=str`.
- Add live MONEY/SMALLMONEY regression tests for `C`, `en_US.UTF-8` and
  `zh_CN.UTF-8`. The tested KES SQL Server instance emits plain numeric text
  for each locale, so the existing exact `Decimal` decoder is retained.
- Decode KES SQL Server `sys.money` / `sys.smallmoney` text through a
  locale-tolerant money decoder that strips currency symbols, grouping
  separators and parentheses signs before building `Decimal`.
- Preserve upstream copyright and modified-file notices; ship Apache-2.0,
  PSF-2.0 and 0BSD texts with source and wheel distributions.
- Use the independent `198lma/asynckb` delivery repository.
- Finalize the distribution and Python import name as `asynckb` and the
  SQLAlchemy URL as `kingbase+asynckb://`.
- Rename C extension namespaces, build/test environment variables, examples,
  and delivery configuration to match the distribution name.
- Retain Python 3.9+ and the shared MySQL, Oracle, and SQL Server KES
  compatibility-mode implementation, including type/OID handling.

## 0.31.0.post12 - 2026-08-07

### Added

- KingbaseES MySQL, Oracle, and SQL Server compatibility modes through the
  `kes_mode` connection option.
- Dynamic KES type discovery and mode-specific codecs.
- Mode-aware transactions, prepared statement handling, COPY behavior, and
  connection pooling.
- SQLAlchemy 2.x asynchronous dialects and Alembic integration for all three
  KES compatibility modes.
- Repository-owned KES unit, integration, framework, asynchronous workflow,
  and resource-cleanup tests.
- GitHub CI, self-hosted KES regression, and tag-based release workflows.

### Verified

- KingbaseES `V009R001C010` MySQL, Oracle, and SQL Server compatibility modes.
- 355 automated test nodes with no failures or skipped tests in the recorded
  local acceptance environment.
- Strict asyncio resource checks with `ResourceWarning` and `RuntimeWarning`
  promoted to errors.

### Compatibility

- Distribution name: `asynckb`.
- Import name: `asynckb`.
- SQLAlchemy URL scheme: `kingbase+asynckb`.
