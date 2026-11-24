import json
import tempfile
import unittest
from pathlib import Path
from app.modules.management.monitoring import read_snapshot

class MonitoringTests(unittest.TestCase):
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"host.json"
            self.assertEqual(read_snapshot(path,100)["status"],"unavailable")
            data=dict(sampled_at=100,cpu_percent=12,cores=2,memory_total=100,memory_available=40,
                      swap_total=0,swap_free=0,disk_total=100,disk_available=20,load=[0.2,0.3,0.4],
                      uptime_seconds=99,cpu_idle=123)
            path.write_text(json.dumps(data))
            result=read_snapshot(path,110)
            self.assertEqual(result["status"],"ok")
            self.assertNotIn("cpu_idle",result)
            self.assertEqual(read_snapshot(path,201)["status"],"stale")
            data["cpu_percent"]=101
            path.write_text(json.dumps(data))
            self.assertEqual(read_snapshot(path,110)["status"],"unavailable")
