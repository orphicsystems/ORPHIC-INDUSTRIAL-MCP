"""Append-only application ledger. Hashes detect corruption, not authenticity."""
from contextlib import contextmanager
import threading
import uuid
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class Ledger:
    def __init__(self, path):
        self._local = threading.local()
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS records (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                id TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, created_at TEXT NOT NULL,
                payload TEXT NOT NULL, parents TEXT NOT NULL,
                previous_hash TEXT NOT NULL, hash TEXT NOT NULL)''')

    @contextmanager
    def connect(self):
        active = getattr(self._local, 'connection', None)
        if active is not None:
            yield active
            return
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @contextmanager
    def transaction(self):
        """Atomically retain a related import; nested scopes use savepoints."""
        active = getattr(self._local, 'connection', None)
        if active is not None:
            savepoint = 'nested_' + uuid.uuid4().hex
            active.execute('SAVEPOINT ' + savepoint)
            try:
                yield self
            except BaseException:
                active.execute('ROLLBACK TO ' + savepoint)
                active.execute('RELEASE ' + savepoint)
                raise
            else:
                active.execute('RELEASE ' + savepoint)
            return
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        self._local.connection = db
        try:
            db.execute('BEGIN IMMEDIATE')
            yield self
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            self._local.connection = None
            db.close()

    @staticmethod
    def decode(row):
        result = dict(row)
        result['payload'] = json.loads(result['payload'])
        result['parents'] = json.loads(result['parents'])
        return result

    def append(self, kind, payload, parents=None):
        parents = list(parents or [])
        if not isinstance(payload, dict) or not isinstance(kind, str) or not kind:
            raise ValueError('Record kind and object payload required')
        if len(set(parents)) != len(parents):
            raise ValueError('Duplicate lineage parents')
        canonical(payload)
        with self.connect() as db:
            if getattr(self._local, 'connection', None) is None:
                db.execute('BEGIN IMMEDIATE')
            rights = []
            for parent in parents:
                row = db.execute('SELECT payload FROM records WHERE id=?', (parent,)).fetchone()
                if not row:
                    raise ValueError(f'Unknown lineage parent: {parent}')
                parent_payload = json.loads(row['payload'])
                if 'permitted_uses' in parent_payload:
                    rights.append(set(parent_payload['permitted_uses']))
            if rights:
                payload = dict(payload)
                if 'permitted_uses' in payload:
                    rights.append(set(payload['permitted_uses']))
                payload['permitted_uses'] = sorted(set.intersection(*rights))
            tail = db.execute('SELECT hash FROM records ORDER BY sequence DESC LIMIT 1').fetchone()
            record = dict(id=f'{kind}:{uuid.uuid4()}', kind=kind,
                          created_at=datetime.now(timezone.utc).isoformat(), payload=payload,
                          parents=parents, previous_hash=tail['hash'] if tail else '0' * 64)
            record['hash'] = digest(record)
            db.execute('INSERT INTO records(id,kind,created_at,payload,parents,previous_hash,hash) VALUES(?,?,?,?,?,?,?)',
                       (record['id'],kind,record['created_at'],canonical(payload),canonical(parents),record['previous_hash'],record['hash']))
        return self.get(record['id'])

    def get(self, record_id):
        with self.connect() as db:
            row = db.execute('SELECT * FROM records WHERE id=?', (record_id,)).fetchone()
        if row is None:
            raise ValueError(f'Unknown record: {record_id}')
        return self.decode(row)

    def list(self, kind=None):
        with self.connect() as db:
            rows = db.execute('SELECT * FROM records ' + ('WHERE kind=? ' if kind else '') + 'ORDER BY sequence',
                              (kind,) if kind else ()).fetchall()
        return [self.decode(row) for row in rows]

    def page(self, after=0, limit=200, kind=None):
        if isinstance(after,bool) or not isinstance(after,int) or after<0 or isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=1000:
            raise ValueError('Record page needs nonnegative cursor and limit 1–1000')
        query='SELECT * FROM records WHERE sequence > ?'
        values=[after]
        if kind is not None:
            if not isinstance(kind,str) or not kind:raise ValueError('kind must be text')
            query+=' AND kind=?';values.append(kind)
        query+=' ORDER BY sequence LIMIT ?';values.append(limit+1)
        with self.connect() as db:rows=db.execute(query,values).fetchall()
        more=len(rows)>limit;rows=rows[:limit]
        records=[self.decode(row) for row in rows]
        return {'records':records,'cursor':records[-1]['sequence'] if records else after,'has_more':more}

    def verify_chain(self):
        previous = '0' * 64
        records = self.list()
        for record in records:
            identity = {k:v for k,v in record.items() if k not in ('sequence','hash')}
            if record['previous_hash'] != previous or digest(identity) != record['hash']:
                return {'valid':False, 'records':len(records), 'failed_sequence':record['sequence']}
            previous = record['hash']
        return {'valid':True, 'records':len(records)}

    def package(self, record_id):
        selected = {}
        def visit(key):
            record = self.get(key)
            if key in selected:
                return
            selected[key] = record
            for parent in record['parents']:
                visit(parent)
        visit(record_id)
        return {'schema':'polyforge.package/0.1', 'root':record_id,
                'records':sorted(selected.values(), key=lambda r:r['sequence']),
                'qualification':'NOT_QUALIFIED', 'integrity':self.verify_chain()}
