import os
import unittest
from unittest.mock import patch
import regcloud


class RegCloudTests(unittest.TestCase):
    @patch.dict(os.environ, {"DEV_HOST": "192.0.2.10", "REGCLOUD_DEV_SERVER_ID": "123"})
    @patch("regcloud.request", return_value={"reglet": {"id": 123, "ip": "192.0.2.11", "status": "active"}})
    def test_wrong_ip(self, request):
        with self.assertRaises(RuntimeError):
            regcloud.server()

    @patch("regcloud.status", return_value="off")
    @patch("regcloud.request")
    def test_already_stopped(self, request, status):
        regcloud.power("stop")
        request.assert_not_called()

    @patch("regcloud.server", return_value={"id": 123, "status": "suspended"})
    def test_unknown_state(self, server):
        with self.assertRaises(RuntimeError):
            regcloud.status()

    @patch("regcloud.time.sleep")
    @patch("regcloud.target", return_value=("123", "192.0.2.10"))
    @patch("regcloud.server", return_value={"id": 123, "status": "active"})
    @patch("regcloud.status", return_value="off")
    @patch("regcloud.request")
    def test_start(self, request, status, server, target, sleep):
        regcloud.power("start")
        request.assert_called_once_with("/123/actions", {"type": "start"})


if __name__ == "__main__":
    unittest.main()
