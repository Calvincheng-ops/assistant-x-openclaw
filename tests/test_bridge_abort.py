import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from openclaw_bridge_websocket import OpenClawBridgeWebSocket


class InlineThread:
    def __init__(self, target=None, args=(), **kwargs):
        self.target, self.args = target, args
    def start(self):
        self.target(*self.args)


class BridgeAbortTest(unittest.TestCase):
    def bridge(self):
        with patch("openclaw_bridge_websocket._load_token", return_value="redacted"):
            b = OpenClawBridgeWebSocket(agent_id="jarvis", namespace="jarvis")
        b._ensure_connected = lambda: True
        return b

    def test_precise_abort_includes_run_id(self):
        b = self.bridge()
        b._stream_run_id = "run-123"
        calls = []
        b._rpc = lambda method, params, timeout: calls.append((method, params)) or {"ok": True}
        with patch("openclaw_bridge_websocket.threading.Thread", InlineThread):
            self.assertTrue(b.abort_current_run())
        self.assertEqual(calls[0][0], "chat.abort")
        self.assertEqual(calls[0][1]["runId"], "run-123")

    def test_session_abort_omits_run_id(self):
        b = self.bridge()
        calls = []
        b._rpc = lambda method, params, timeout: calls.append((method, params)) or {"ok": True}
        b._send_stop_sync()
        self.assertNotIn("runId", calls[0][1])


if __name__ == "__main__":
    unittest.main()
