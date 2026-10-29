# Private, source-bound releases

`scripts/create-release.py` creates a local source bundle from a completed
verification report. It does not run tests, commit files, push to Git, publish a
package, sign a release, or claim physical material qualification.

Run it after the final source snapshot and installed wheel have passed the
checks recorded by the platform verification report:

```sh
source scripts/env.sh
python scripts/create-release.py \
  --output-dir /tmp/polyforge-release \
  --verification-report /tmp/polyforge-verification.json \
  --wheel /tmp/polyforge-wheel/polyforge_material_engine-0.3.0-py3-none-any.whl
```

The output directory must be absent, and its parent must already exist without
symbolic links. A destination created concurrently is preserved. The report and
wheel should live outside the checkout's selected source roots. The wheel is
optional; including it requires the report's top-level `wheel_sha256` to match
the exact original wheel bytes.

## Required verification identity

The UTF-8 JSON report must have `status: "passed"` and a nonempty relative-path
map named `source_sha256`. A platform report may instead supply
`frozen_sources_and_tests.source_sha256`. If it supplies both, they must agree.
Every included runtime, test, script and configuration file must have the exact
current SHA256 identity in that map. Missing, malformed or changed source
identities refuse the release before the destination is created. Duplicate JSON
keys, nonfinite numbers, unsafe map paths and symbolic-link inputs are refused.

The utility preserves the supplied report verbatim as `verification/report.json`.
It records omitted report identities without reading their filesystem paths.
It does not establish whether a caller-authored report truthfully describes
the claimed tests. Review of the retained logs, test coverage and report origin
remains necessary; SHA256 identity is not a signature or an audit authority.

## Bundle contents and exclusions

Selected roots are `.github`, `.gitignore`, `README.md`, `pyproject.toml`,
`requirements.lock`, `docs`, `polyforge`, `runner`, `scripts`, `tests` and
`workers`. Original source and documentation bytes appear under `source/`.
All documentation and Markdown files receive independent manifest hashes;
they are not represented as tested runtime code. The optional wheel appears
under `packages/`. The manifest includes every member's size and digest, the
verification report's identity, and explicit false publication/signing/physical
qualification/hosted-CI authority flags.

The selection excludes Git metadata, ledgers and databases, private workspace
state, worker environments, caches, build products, Rust targets, egg metadata,
credential/private directories, `.env` files, known access/exchange configuration
filenames, token/key/certificate files and symbolic links. A JSON object declaring
the access-config schema is excluded even with another filename. Excluded paths
and report sources absent from the bundle are listed in the manifest.

These are source-bundle selection rules, not a general secret scanner. Review
the selected source and reports for accidentally embedded credentials and
confidential content. Documents, original audit evidence and recipe-related
source can be proprietary. Keep the resulting bundle private unless publication
of those exact contents is authorized. Workspace evidence backups are a separate
operation; this bundle does not restore the ledger or external artifact store.

The profile permits 20,000 selected source files, 64 MiB per source file or wheel,
512 MiB of selected source bytes and a 16 MiB report. The ZIP uses sorted member
order, fixed 1980 timestamps, private regular-file permissions and no Zip64.
Repeated builds from the same selected bytes, report and wheel produce identical
archive bytes. The utility captures the verified source bytes before packaging,
then reopens the resulting ZIP and compares every original member. It creates
the output directory exclusively only after that check, writes private files,
and verifies the completed archive again. This is not a transactional directory
promotion service: consumers should require a completed `release.json` and verify
its archive/manifest digests before using the bundle.

The resulting files are:

- `polyforge-source-release.zip`: original source, report, optional wheel and
  embedded manifest.
- `manifest.json`: the exact manifest also embedded in the ZIP.
- `release.json`: archive and manifest digests, file counts and optional wheel
  identity, with publication and signing explicitly false.

Tests exercise actual archive round trips, deterministic output, exact wheel
retention, stale/missing source refusal, private-file exclusion, malformed
reports, symbolic links and special files, byte/file budgets, pre-existing and
racing destinations, captured-byte identity and produced-archive corruption.
