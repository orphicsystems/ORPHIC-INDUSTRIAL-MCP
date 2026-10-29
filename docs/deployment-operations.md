# Optional workspace access and verified recovery

POLYFORGE now supplies optional hashed-token identities, viewer/researcher/admin
route policies, expiring browser sessions, and complete ledger/artifact snapshot
and restore utilities. The original unauthenticated loopback workspace remains
the default. These tools operate on one shared workspace; customer tenant
isolation, a public hosting service and a remote backup destination are separate
deployment work.

## Configure identities

`AccessControl.from_file(path)` reads a regular UTF-8 JSON file of at most 64 KiB.
It accepts exactly this schema:

```json
{
  "schema": "polyforge.access_config/0.1",
  "session_ttl_seconds": 900,
  "users": [
    {
      "user_id": "researcher1",
      "token_sha256": "<SHA256 of a private random token, 64 lowercase hex characters>",
      "role": "researcher"
    }
  ]
}
```

The digest placeholder must be replaced with the actual digest. There are at
most 128 distinct users and credential digests. User IDs accept bounded ASCII
letters, digits, dots, underscores, `@` and hyphens. Roles are exactly `viewer`,
`researcher` or `admin`; session lifetime is an integer from 60 to 86,400 seconds.
Duplicate JSON keys, unknown fields, duplicate identities/digests and invalid
values fail closed. An absent or invalid configured file never silently enables
anonymous access.

Use a cryptographically random token for each individual account. Authentication
accepts 32–256 URL-safe ASCII token characters; the digest does not turn a weak
human password into a strong credential. For example, this local preparation
creates private files without printing the token or replacing existing files:

```python
from pathlib import Path
import hashlib, json, os, secrets

private = Path('.polyforge')
private.mkdir(exist_ok=True)
token_file, config_file = private / 'admin.token', private / 'access.json'
if token_file.exists() or config_file.exists():
    raise ValueError('Choose new private filenames; existing credentials are preserved')
token = secrets.token_urlsafe(32)
config = {'schema': 'polyforge.access_config/0.1', 'session_ttl_seconds': 900,
          'users': [{'user_id': 'owner', 'role': 'admin',
                     'token_sha256': hashlib.sha256(token.encode()).hexdigest()}]}
for path, text in [(token_file, token + '\n'), (config_file, json.dumps(config, indent=2) + '\n')]:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as output:
        output.write(text)
```

The existing `.polyforge` directory is excluded from Git. Credential files and
environment variables are not copied by the workspace backup utility. Ledger
records and original evidence blobs are copied exactly; any confidential content
in those records remains confidential in the archive.

Stop the existing backend before starting another owner of the same ledger:

```sh
source scripts/env.sh
polyforge --db .polyforge/ledger.sqlite3 serve --port 8080 \
  --auth-config .polyforge/access.json
```

The browser redirects an unauthenticated workspace visit to `/login`. The token
is submitted in a JSON body to the exact workspace Origin; it is never placed in
a URL. Browser session cookies are `HttpOnly`, `SameSite=Strict` and bounded by
the configured lifetime. The server stores only session digests in memory; a
restart invalidates all sessions. At most eight sessions per user are active;
issuing another revokes that user's oldest session. Bearer-token revocation or
role rotation uses a reviewed configuration update and server restart, rather
than merely logging out a browser session.

CLI, MCP and Rust/Bevy clients use `POLYFORGE_API_TOKEN` for bearer authentication.
For an interactive shell, the private token can be loaded without placing its
value in command arguments:

```sh
export POLYFORGE_API_TOKEN
read -r POLYFORGE_API_TOKEN < .polyforge/admin.token
# Run the selected POLYFORGE client against the configured endpoint.
unset POLYFORGE_API_TOKEN
```

Python callers may alternatively provide `API(endpoint, token=...)`. Authenticated
clients must use HTTPS or loopback, and must not follow redirects with credentials.
Tokens do not belong in ledger records, diagnostics, source files or shared logs.

## Role and HTTP boundaries

| Role | Delivered policy |
| --- | --- |
| Viewer | Read workspace data and original artifacts; log out of its session. |
| Researcher | Viewer access plus supported research operations, records/artifacts, jobs, workflows and example preparation. |
| Administrator | Administrative actions and operations such as journal posting/reversal and internal stock reservation/release. |

Machine-command requests remain subject to the domain's explicit denial; an
administrator role does not confer physical execution or manufacturing release.
Likewise, authenticated identity does not authenticate laboratory evidence or
make a caller-authored actor/rationale a signed scientific approval.

The middleware checks the effective operation behind jobs, frozen workflows and
program compilation, in addition to the transport route. Researcher access to
`/api/jobs` cannot grant administrator access to a queued journal/stock or machine
operation. Administrative account and stock declarations also require the
appropriate role. This is a shared-workspace role boundary, not per-record tenant
partitioning or per-user ownership of every research job.

Cookie-authenticated writes require the exact workspace Origin. Duplicate
credential headers and conflicting valid bearer/session identities are rejected.
Bearer authentication supports non-browser tools; any supplied Origin must still
match the selected deployment. Login/logout/session transport is owned by the
HTTP server; the access helper does not set cookies or infer reverse-proxy trust.

## TLS proxy deployment

The backend continues to bind only to loopback. A separately configured local
TLS reverse proxy may front it using the explicit public HTTPS origin:

```sh
polyforge --db .polyforge/ledger.sqlite3 serve --port 8080 \
  --auth-config .polyforge/access.json \
  --public-origin https://polyforge.example.internal
```

The proxy must send the selected loopback Host to the backend and preserve the
browser's public Origin. `--public-origin` requires enabled access control, uses
an exact HTTPS origin and adds `Secure` to browser cookies. It does not configure
certificates, DNS, the proxy or hosting, and does not trust an arbitrary forwarded
Origin header. Keep one backend process per ledger. TLS hosting, remote access,
credential provisioning, operational monitoring and network policy need their
actual deployment configuration and verification.

## Snapshot and restore

The commands create an archive and restore it into a new workspace:

```sh
source scripts/env.sh
polyforge --db .polyforge/ledger.sqlite3 workspace-backup \
  --output /tmp/polyforge-workspace.zip
polyforge workspace-restore /tmp/polyforge-workspace.zip \
  --target /tmp/polyforge-restored
polyforge --db /tmp/polyforge-restored/ledger.sqlite3 integrity
```

These are local administrative utilities, not HTTP endpoints accepting arbitrary
filesystem paths. `create_backup(database_path, output_archive, artifact_root=None)`
uses SQLite's online backup API. It supports a live WAL writer while capturing a
consistent committed snapshot. Only the private completed snapshot is normalized
to a standalone DELETE-journal database; the source and its journal mode are
unchanged. The snapshot is validated through an immutable read-only connection.

The archive contains `manifest.json`, `ledger.sqlite3` and the deduplicated,
content-addressed blobs referenced by that snapshot. It excludes unreferenced
orphan blobs, worker environments, scripts, credentials and environment values.
It checks SQLite integrity, the selected exact ledger schema, every record hash,
ordered ancestry, the final chain hash, artifact sizes and complete blob digests.
The source schema is restricted to exact known application definitions: the
ledger tables, its generated ID index, the manufacturing/learning/lifecycle/edge
uniqueness indexes, and the complete FTS5 evidence-search table/shadow-table/insert
trigger group. The search group may be absent in a minimal ledger; a partial or
changed group is refused. SQL comparison preserves quoted literal values, so a
changed partial-index predicate or search-trigger record kind cannot pass through
case folding. Unknown tables, views, indexes and triggers are refused instead of
copied as executable schema or unreviewed private data. A future schema migration
needs an explicit compatible backup profile.

The profile permits at most 200,000 records, 256 MiB of database bytes, 64 MiB per
blob, 1 GiB of database/blob bytes and 20,000 ZIP entries. The manifest is at most
16 MiB and the ZIP central directory at most 8 MiB. The selected ZIP profile is
single-volume, stored/deflated, without archive comments or Zip64. Large external
stores need a separately selected streaming/object-store profile; a size limit
is never silently bypassed.

`restore_backup(archive, target_dir)` requires an absent destination. It verifies
the entire manifest, database and exact referenced blob set inside a private
staging directory, then uses Linux's atomic `renameat2(RENAME_NOREPLACE)` to promote
the complete workspace. A destination created during validation is preserved.
Unsupported atomic-promotion platforms fail without falling back to replacement.
Traversal paths, symbolic links, duplicate entries, unsupported/encrypted entries,
missing/extra files, inconsistent declarations and byte-budget violations are
rejected. Files and directories are synchronized before/after promotion.

Archives and restored databases use mode `0600`; restored blobs use mode `0400`
and the workspace directory mode `0700`. The return value includes the checked
manifest plus `status`, `archive_sha256` and the local archive/restore path. Hashes
provide integrity, not a signed backup origin or source authenticity. Restore is
offline into a new path; switching the active service to it is an explicit
operational step after stopping the prior owner. Offsite storage, scheduled
retention, encryption/key management and recovery drills are deployment work.

## Validation

The focused suites exercise real SQLite snapshots, WAL transaction boundaries,
hash/ancestry failures, duplicate and missing blobs, invalid manifests,
self-consistent archives with forbidden schema objects, symbolic links, ZIP
budgets and a deterministic destination race. Access tests cover role policies,
credential ambiguity, session expiry/restart/logout, concurrent issuance and
bounded collision failure. Integrated HTTP and installed-package verification
belong to the root platform report; passing these utilities does not establish
physical machine, material or laboratory qualification.
