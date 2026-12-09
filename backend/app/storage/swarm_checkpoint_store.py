"""Versioned JSON checkpoint storage for lightweight swarm missions."""
import hashlib
import json
import sqlite3
import time
from pathlib import Path


class SwarmCheckpointStore:
    VERSION = 2

    def __init__(self, database='data/integrated_swarm_state.db'):
        self.database = str(database)
        Path(database).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute('PRAGMA journal_mode=WAL')
            conn.execute('CREATE TABLE IF NOT EXISTS swarm_checkpoints (mission_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL, updated_at REAL NOT NULL)')

    def connect(self):
        conn = sqlite3.connect(self.database, timeout=10)
        conn.execute('PRAGMA synchronous=FULL')
        return conn

    def save(self, mission_id, state, expected_revision=0):
        if not isinstance(mission_id, str) or not mission_id.strip():
            raise ValueError('Invalid mission ID')
        if not isinstance(state, dict) or type(expected_revision) is not int or expected_revision < 0:
            raise ValueError('Invalid checkpoint input')
        payload = json.dumps({'schema_version': self.VERSION, 'state': state}, allow_nan=False, sort_keys=True)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT revision FROM swarm_checkpoints WHERE mission_id=?', (mission_id,)).fetchone()
            revision = row[0] if row else 0
            if revision != expected_revision:
                raise ValueError('Checkpoint revision conflict')
            revision += 1
            conn.execute('INSERT INTO swarm_checkpoints VALUES (?,?,?,?,?) ON CONFLICT(mission_id) DO UPDATE SET revision=excluded.revision,payload=excluded.payload,digest=excluded.digest,updated_at=excluded.updated_at', (mission_id,revision,payload,digest,time.time()))
        return revision

    def load(self, mission_id):
        with self.connect() as conn:
            row = conn.execute('SELECT revision,payload,digest FROM swarm_checkpoints WHERE mission_id=?', (mission_id,)).fetchone()
        if row is None:
            return None
        revision,payload,digest = row
        if hashlib.sha256(payload.encode()).hexdigest() != digest:
            raise ValueError('Checkpoint integrity failure')
        envelope = json.loads(payload)
        if envelope.get('schema_version') != self.VERSION or not isinstance(envelope.get('state'),dict):
            raise ValueError('Unsupported checkpoint schema')
        return {'revision': revision, 'state': envelope['state']}
