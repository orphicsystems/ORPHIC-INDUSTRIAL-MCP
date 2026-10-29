"""Optional identities and bounded local sessions for one POLYFORGE workspace.

This module supplies authentication and route policy. The HTTP owner must still
check the selected Host, require the exact Origin for cookie-authenticated
writes, reject duplicate credential headers and authorize queued operations as
well as their transport route. It provides no workspace/tenant isolation.
"""
from dataclasses import dataclass
import hashlib
import hmac
import json
import math
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import unquote, urlsplit


SCHEMA = 'polyforge.access_config/0.1'
COOKIE_NAME = 'polyforge_session'
MAX_CONFIG_BYTES = 64 * 1024
MAX_USERS = 128
MAX_SESSIONS = 1024
MAX_USER_SESSIONS = 8
_TOKEN = re.compile(r'[A-Za-z0-9_-]{32,256}\Z', re.ASCII)
_DIGEST = re.compile(r'[a-f0-9]{64}\Z', re.ASCII)
_USER = re.compile(r'[A-Za-z0-9_.@-]{1,128}\Z', re.ASCII)
_ROLES = frozenset({'viewer', 'researcher', 'admin'})
_ADMIN_PREFIXES = ('/api/admin', '/api/access', '/api/security', '/api/settings',
                   '/api/backup', '/api/restore', '/api/workspace/backup',
                   '/api/workspace/restore', '/api/auth/users')
_PRIVILEGED_OPERATIONS = frozenset({'apply_machine_change', 'post_journal_entry',
    'reverse_journal_entry', 'reserve_internal_stock', 'release_internal_stock'})


@dataclass(frozen=True)
class Principal:
    user_id: str
    role: str


@dataclass(frozen=True)
class _Session:
    principal: Principal
    expires_at: float
    ordinal: int


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate access configuration key')
        result[key] = value
    return result


def _invalid_constant(_):
    raise ValueError('Nonfinite access configuration number')


def _route(path):
    if not isinstance(path, str) or not path.startswith('/') or len(path) > 4096:
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in path) or '\\' in path:
        return None
    try:
        parsed = urlsplit(path)
        if parsed.scheme or parsed.netloc or parsed.fragment:
            return None
        route = unquote(parsed.path, errors='strict')
    except (ValueError, UnicodeError):
        return None
    if ('%' in route or '\\' in route or '//' in route
            or any(piece in ('.', '..') for piece in route.split('/'))
            or any(ord(char) < 32 or ord(char) == 127 for char in route)):
        return None
    return route.rstrip('/') or '/'


class AccessControl:
    """Disabled by default; explicit configuration enables strict role checks."""

    cookie_name = COOKIE_NAME

    def __init__(self, config=None, *, clock=None):
        self.enabled = config is not None
        self._clock = clock or time.monotonic
        self._lock = threading.RLock()
        self._sessions = {}
        self._ordinal = 0
        self._users = {}
        self.session_ttl_seconds = 0
        if config is None:
            return
        if (not isinstance(config, dict)
                or set(config) != {'schema', 'users', 'session_ttl_seconds'}
                or config['schema'] != SCHEMA):
            raise ValueError('Access configuration requires its exact schema fields')
        ttl = config['session_ttl_seconds']
        if type(ttl) is not int or not 60 <= ttl <= 86400:
            raise ValueError('Session TTL must be an integer from 60 through 86400 seconds')
        users = config['users']
        if not isinstance(users, list) or not 1 <= len(users) <= MAX_USERS:
            raise ValueError('Access configuration requires 1–128 users')
        known_hashes = set()
        for user in users:
            if not isinstance(user, dict) or set(user) != {'user_id', 'token_sha256', 'role'}:
                raise ValueError('User requires exactly user_id, token_sha256 and role')
            identity, token_hash, role = user['user_id'], user['token_sha256'], user['role']
            if (not isinstance(identity, str) or not _USER.fullmatch(identity)
                    or identity in self._users or not isinstance(token_hash, str)
                    or not _DIGEST.fullmatch(token_hash) or token_hash in known_hashes
                    or not isinstance(role, str) or role not in _ROLES):
                raise ValueError('User identities, credential digests and roles must be valid and unique')
            known_hashes.add(token_hash)
            self._users[identity] = (Principal(identity, role), token_hash)
        self.session_ttl_seconds = ttl

    @classmethod
    def from_file(cls, path, *, clock=None):
        path = Path(path)
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_CONFIG_BYTES:
            raise ValueError('Access configuration must be a regular file of at most 64 KiB')
        try:
            with path.open('rb') as handle:
                raw = handle.read(MAX_CONFIG_BYTES + 1)
            if len(raw) > MAX_CONFIG_BYTES:
                raise ValueError('Access configuration exceeds 64 KiB')
            config = json.loads(raw.decode('utf-8'), object_pairs_hook=_object,
                                parse_constant=_invalid_constant)
        except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            raise ValueError('Access configuration must be bounded strict UTF-8 JSON') from exc
        return cls(config, clock=clock)

    def _credential(self, token):
        if not self.enabled or not isinstance(token, str) or not _TOKEN.fullmatch(token):
            return None
        incoming = hashlib.sha256(token.encode('ascii')).hexdigest()
        principal = None
        # All configured credential digests are compared. No raw token enters
        # persistent configuration, instance state, a session or a diagnostic.
        for user, expected in self._users.values():
            if hmac.compare_digest(incoming, expected):
                principal = user
        return principal

    def authenticate_bearer(self, header):
        if not isinstance(header, str) or not header.startswith('Bearer '):
            return None
        return self._credential(header[len('Bearer '):])

    @staticmethod
    def _cookie_token(header):
        if (not isinstance(header, str) or not header or len(header) > 4096
                or any(ord(char) < 32 or ord(char) == 127 for char in header)):
            return None
        token = None
        for part in header.split(';'):
            if '=' not in part:
                if part.strip():
                    return None
                continue
            name, value = (piece.strip() for piece in part.split('=', 1))
            if name == COOKIE_NAME:
                if token is not None or not _TOKEN.fullmatch(value):
                    return None
                token = value
        return token

    def _now(self):
        now = self._clock()
        if type(now) not in (int, float) or not math.isfinite(now):
            raise ValueError('Session clock is unavailable')
        return now

    def _prune(self, now):
        for key in [key for key, session in self._sessions.items() if now >= session.expires_at]:
            del self._sessions[key]

    def issue_session(self, token):
        if not self.enabled:
            raise ValueError('Access control is not enabled')
        principal = self._credential(token)
        if principal is None:
            raise PermissionError('Invalid credentials')
        with self._lock:
            now = self._now()
            self._prune(now)
            owned = [(key, session) for key, session in self._sessions.items()
                     if session.principal == principal]
            if len(owned) >= MAX_USER_SESSIONS:
                oldest = min(owned, key=lambda item: item[1].ordinal)[0]
                del self._sessions[oldest]
            if len(self._sessions) >= MAX_SESSIONS:
                raise ValueError('Session capacity exceeded')
            for _ in range(8):
                opaque = secrets.token_urlsafe(32)
                key = hashlib.sha256(opaque.encode('ascii')).hexdigest()
                if key not in self._sessions:
                    break
            else:
                raise ValueError('Session identity could not be allocated')
            self._ordinal += 1
            self._sessions[key] = _Session(principal, now + self.session_ttl_seconds, self._ordinal)
            return opaque, principal

    def authenticate_session(self, cookie_header):
        token = self._cookie_token(cookie_header)
        if not self.enabled or token is None:
            return None
        incoming = hashlib.sha256(token.encode('ascii')).hexdigest()
        with self._lock:
            self._prune(self._now())
            principal = None
            for expected, session in self._sessions.items():
                if hmac.compare_digest(incoming, expected):
                    principal = session.principal
            return principal

    def revoke_session(self, cookie_header):
        token = self._cookie_token(cookie_header)
        if not self.enabled or token is None:
            return False
        incoming = hashlib.sha256(token.encode('ascii')).hexdigest()
        with self._lock:
            self._prune(self._now())
            matched = None
            for expected in self._sessions:
                if hmac.compare_digest(incoming, expected):
                    matched = expected
            if matched is None:
                return False
            del self._sessions[matched]
            return True

    def authorize(self, principal, method, path):
        route = _route(path)
        if route is None or method not in {'GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE'}:
            return False
        if not self.enabled:
            return True
        if (not isinstance(principal, Principal) or not isinstance(principal.user_id, str)
                or not isinstance(principal.role, str)):
            return False
        stored = self._users.get(principal.user_id)
        if stored is None or stored[0] != principal:
            return False
        if principal.role == 'admin':
            return True
        if any(route == prefix or route.startswith(prefix + '/') for prefix in _ADMIN_PREFIXES):
            return False
        if route.startswith('/api/operations/') and route.rsplit('/', 1)[-1] in _PRIVILEGED_OPERATIONS:
            return False
        if method in {'GET', 'HEAD'}:
            return True
        if method == 'POST' and route == '/api/auth/logout':
            return True
        if principal.role != 'researcher' or method != 'POST':
            return False
        if route in {'/api/records', '/api/artifacts', '/api/artifacts/raw', '/api/jobs',
                     '/api/workflows', '/api/workflows/compile', '/api/demo'}:
            return True
        return bool(re.fullmatch(r'/api/operations/[a-z][a-z0-9_]{0,79}', route)
                    or re.fullmatch(r'/api/[a-z][a-z0-9-]{0,79}/demo', route)
                    or re.fullmatch(r'/api/jobs/[^/]{1,200}/(?:cancel|retry)', route)
                    or re.fullmatch(r'/api/workflows/[^/]{1,200}/(?:cancel|checkpoint|resume)', route))
