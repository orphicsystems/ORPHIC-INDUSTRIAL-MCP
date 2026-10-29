"""Content-addressed retained evidence for POLYFORGE.

Digests establish byte identity and detect corruption. They do not authenticate an
instrument, a specimen, a source's statements, or legal permission to use data.
"""
from copy import deepcopy
import hashlib
import os
from pathlib import Path
import re
import tempfile

from .ledger import canonical

MAX_ARTIFACT_BYTES = 64 * 1024 * 1024
REVISION = 'polyforge.artifacts/0.1'
_NATURE_CHANNELS = {
    'physical': {'instrument', 'manual'},
    'reported': {'document', 'manual'},
    'simulation': {'solver'},
    'prediction': {'model'},
    'synthetic': {'synthetic_generator'},
}
_MEDIA_TYPE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9!#$&^_.+\-]*/[A-Za-z0-9][A-Za-z0-9!#$&^_.+\-]*$')
_DIGEST = re.compile(r'^[a-f0-9]{64}$')


def _rights(value):
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise ValueError('permitted_uses must be a list of nonempty use names')
    return sorted(set(value))


class ArtifactStore:
    """Retain bytes under a controlled root and append their scientific metadata."""

    def __init__(self, ledger, root=None):
        self.ledger = ledger
        self.root = Path(root if root is not None else ledger.path.parent / 'artifacts').resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, content, filename, media_type='application/octet-stream', parents=None, metadata=None):
        if not isinstance(content, bytes):
            raise ValueError('Artifact content must be bytes')
        if len(content) > MAX_ARTIFACT_BYTES:
            raise ValueError('Artifact exceeds the 64 MiB limit')
        if (not isinstance(filename, str) or not filename.strip() or len(filename) > 240 or
                filename in ('.', '..') or '/' in filename or '\\' in filename or
                any(ord(char) < 32 or ord(char) == 127 for char in filename)):
            raise ValueError('filename must be a plain nonempty basename without path or control characters')
        if not isinstance(media_type, str) or not _MEDIA_TYPE.fullmatch(media_type):
            raise ValueError('media_type must be a MIME type without header parameters or control characters')
        if parents is not None and (not isinstance(parents, list) or any(not isinstance(p, str) for p in parents)):
            raise ValueError('parents must be a list of record IDs')
        parents = list(parents or [])
        if len(set(parents)) != len(parents):
            raise ValueError('Duplicate artifact parents')
        if not isinstance(metadata, dict):
            raise ValueError('Artifact metadata with explicit permitted_uses is required')
        metadata = deepcopy(metadata)
        if any(not isinstance(key, str) for key in metadata):
            raise ValueError('Artifact metadata keys must be text')
        forbidden = {'filename', 'media_type', 'sha256', 'size_bytes', 'storage_path', 'path', 'schema', 'revision'} & set(metadata)
        if forbidden:
            raise ValueError('Artifact metadata cannot override owned content/storage fields')
        own_rights = _rights(metadata.get('permitted_uses'))
        if not own_rights:
            raise ValueError('New artifact declarations require at least one explicit permitted use')
        effective = set(own_rights)
        for parent in parents:
            record = self.ledger.get(parent)
            if 'permitted_uses' in record['payload']:
                effective &= set(_rights(record['payload']['permitted_uses']))
        nature = metadata.get('nature', 'reported')
        if not isinstance(nature, str) or nature not in _NATURE_CHANNELS:
            raise ValueError('Unsupported evidence nature')
        channel = metadata.get('capture_channel', next(iter(sorted(_NATURE_CHANNELS[nature]))))
        if not isinstance(channel, str) or channel not in _NATURE_CHANNELS[nature] | {'transformation'}:
            raise ValueError('Artifact nature and capture channel disagree')
        metadata.update(nature=nature, capture_channel=channel, permitted_uses=sorted(effective))
        canonical(metadata)
        sha256 = hashlib.sha256(content).hexdigest()
        payload = dict(metadata, schema='polyforge.evidence_artifact/0.1', revision=REVISION,
                       filename=filename, media_type=media_type, sha256=sha256, size_bytes=len(content))
        folder = self.root / sha256[:2]
        folder.mkdir(exist_ok=True)
        if not folder.resolve().is_relative_to(self.root):
            raise ValueError('Artifact storage prefix escapes the configured root')
        target = folder / sha256
        if target.exists() or target.is_symlink():
            self._verify_file(target, sha256, len(content))
        else:
            # Linking a completed temporary file publishes the blob atomically
            # without ever replacing an existing digest, including under races.
            temp_name = None
            try:
                with tempfile.NamedTemporaryFile(dir=folder, prefix='.incoming-', delete=False) as handle:
                    temp_name = handle.name
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(temp_name, 0o400)
                try:
                    os.link(temp_name, target)
                except FileExistsError:
                    self._verify_file(target, sha256, len(content))
                directory = os.open(folder, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            finally:
                if temp_name is not None:
                    Path(temp_name).unlink(missing_ok=True)
        # Parent existence and declared rights were checked before any disk work.
        # An exceptional DB failure can leave an unreferenced immutable blob,
        # never a registered artifact referring to incomplete bytes.
        return self.ledger.append('evidence_artifact', payload, parents)

    def _record_path(self, record_id):
        record = self.ledger.get(record_id)
        if record['kind'] != 'evidence_artifact':
            raise ValueError('Artifact ID must reference an evidence_artifact')
        data = record['payload']
        sha256 = data.get('sha256')
        size = data.get('size_bytes')
        if not isinstance(sha256, str) or not _DIGEST.fullmatch(sha256):
            raise ValueError('Artifact has an invalid content identity')
        if isinstance(size, bool) or not isinstance(size, int) or not 0 <= size <= MAX_ARTIFACT_BYTES:
            raise ValueError('Artifact has an invalid retained size')
        path = self.root / sha256[:2] / sha256
        if not path.resolve().is_relative_to(self.root):
            raise ValueError('Artifact storage path escapes its configured root')
        return record, path

    def _verify_file(self, path, sha256, size):
        if path.is_symlink() or not path.is_file():
            raise ValueError('Retained artifact blob is absent or is not a regular retained file')
        if path.stat().st_size != size:
            raise ValueError('Retained artifact size mismatch')
        try:
            with path.open('rb') as handle:
                content = handle.read(MAX_ARTIFACT_BYTES + 1)
        except OSError as exc:
            raise ValueError('Retained artifact blob cannot be read') from exc
        if len(content) != size or hashlib.sha256(content).hexdigest() != sha256:
            raise ValueError('Retained artifact digest mismatch')
        return content

    def read(self, record_id):
        record, path = self._record_path(record_id)
        return self._verify_file(path, record['payload']['sha256'], record['payload']['size_bytes'])

    def path_for(self, record_id):
        """Return a verified local path for a trusted worker, not an API path."""
        record, path = self._record_path(record_id)
        self._verify_file(path, record['payload']['sha256'], record['payload']['size_bytes'])
        return path

    def require_use(self, record_id, permitted_use='research'):
        """Check declared transformation use; this is not an authentication ACL."""
        if not isinstance(permitted_use, str) or not permitted_use.strip():
            raise ValueError('permitted_use must be a nonempty use name')
        record, _ = self._record_path(record_id)
        if permitted_use not in _rights(record['payload'].get('permitted_uses', [])):
            raise ValueError(f'Artifact does not permit the requested use: {permitted_use}')
        return record
