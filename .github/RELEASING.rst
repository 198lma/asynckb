.. Modified for asynckb: independent distribution and KES compatibility.

Releasing asynckb
==================

The authoritative release process is documented in ``docs/DELIVERY.md``.

The release tag must be ``v`` followed by ``project.version`` in
``pyproject.toml``. The Release workflow checks the runtime version,
builds 12 driver wheels, generates ``SHA256SUMS`` and publishes those assets
on tag push. Manual builds only create Actions artifacts. Linux ARM64 is a
separate manual build option.

Run ``Publish wheels`` on the release tag to promote the same checked wheels
to TestPyPI or PyPI with Trusted Publishing. Set up the corresponding
publisher and GitHub environment first, as described in the delivery guide.

Run the protected ``KES Integration`` workflow for all three compatibility
modes before creating the tag.  Never place KES credentials in the tag,
release notes, workflow file, or repository variables.
