import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from app.modules.identity import erasure_ledger as ledger, erasure_remote as remote

class RemoteLedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name)/"erased.jsonl"
        self.file.touch()
        env = patch.dict(os.environ, {"APP_ENV":"prod","ERASURE_LEDGER":str(self.file),"ERASURE_REMOTE_REQUIRED":"true"})
        env.start()
        self.addCleanup(env.stop)

    def test_remote_failure_blocks_local_intent(self):
        uid = uuid4()
        with patch.object(remote,"record",side_effect=remote.RemoteUnavailable()):
            with self.assertRaises(ledger.LedgerUnavailable):
                ledger.record(uid)
        self.assertEqual(ledger.read_ids(),set())

    def test_remote_before_local_and_idempotence(self):
        uid = uuid4()
        def verify(row):
            self.assertNotIn(str(uid).encode(), self.file.read_bytes()) if store.call_count == 1 else None
            self.assertEqual(row["account_id"],str(uid))
        with patch.object(remote,"record",side_effect=verify) as store:
            ledger.record(uid)
            initial = self.file.read_bytes()
            ledger.record(uid)
            self.assertEqual(store.call_count,2)
        self.assertEqual(self.file.read_bytes(),initial)
        self.assertEqual(ledger.read_ids(),{uid})

    def test_reconciliation_union(self):
        local, restored = uuid4(), uuid4()
        with patch.object(remote,"record"):
            ledger.record(local)
        row = {"account_id":str(restored),"recorded_at":"2026-01-01T00:00:00+00:00"}
        with patch.object(remote,"reconcile",side_effect=lambda rows:{**rows,restored:row}):
            ledger.reconcile()
            initial = self.file.read_bytes()
            ledger.reconcile()
        self.assertEqual(ledger.read_ids(),{local,restored})
        self.assertEqual(self.file.read_bytes(),initial)

    def test_reconciliation_unavailable(self):
        with patch.object(remote,"reconcile",side_effect=remote.RemoteUnavailable()):
            with self.assertRaises(ledger.LedgerUnavailable):
                ledger.reconcile()

    def test_invalid_remote_record(self):
        with self.assertRaises(ValueError):
            remote.decode('{"account_id":"bad","recorded_at":"2026-01-01T00:00:00+00:00"}')
