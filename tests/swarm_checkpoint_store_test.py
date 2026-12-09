import sqlite3
from tempfile import TemporaryDirectory
from pathlib import Path
from backend.app.storage.swarm_checkpoint_store import SwarmCheckpointStore


def rejects(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('Expected rejection')


def main():
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / 'test.db'
        store = SwarmCheckpointStore(db)
        assert store.load('M') is None
        print('PASS: missing checkpoint')
        state = {'cycle': 1, 'isolated': [2], 'latched': True}
        assert store.save('M', state) == 1
        assert SwarmCheckpointStore(db).load('M') == {'revision': 1, 'state': state}
        print('PASS: durable round trip')
        rejects(lambda: store.save('M', {}, 0))
        print('PASS: stale revision rejected')
        assert store.save('M', {'cycle': 2}, 1) == 2
        print('PASS: atomic update')
        rejects(lambda: store.save('M', {'bad': float('nan')}, 2))
        assert store.load('M')['revision'] == 2
        print('PASS: invalid state preserves previous commit')
        with sqlite3.connect(db) as conn:
            conn.execute("UPDATE swarm_checkpoints SET payload='{}' WHERE mission_id='M'")
        rejects(lambda: store.load('M'))
        print('PASS: corrupted payload rejected')
    print('ALL 6 SWARM CHECKPOINT STORAGE TESTS PASSED')


if __name__ == '__main__':
    main()
