"""Offline checks for the plugin. All guard responses are fake."""
from pathlib import Path
import json
import sys
import os
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = Path(os.environ.get("MG_VERIFY_PLUGIN") or ROOT / "plugins/codex-model-guard")
sys.path.insert(0, str(PLUGIN / "scripts"))
import bridge


class PluginTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(name="示例 Alpha", id="private-id", turn="private-turn",
                        held=True, top="Sol", sol=0.56, astra=0.001, p=0.56, phase="requested",
                        verdict="match", policy="default", auto=True, reason=None)
        self.data = dict(active=[self.row, dict(self.row, name="示例 B", phase="paused", manual=True)],
                         recent=[dict(self.row, phase="ended", name="最近 C", due=1352339810)],
                         settings=dict(normal=30, paused=10, auto=True, overrides={"secret": True}),
                         generation="private-tag", health="OK",
                         events=[dict(self.row, when="2026-01-02", kind="PAUSE", detail="private-data"),
                                 dict(self.row, when="2026-01-01", kind="RESUME")])
        mock = patch.object(bridge, "read_panel", return_value=self.data)
        self.panel = mock.start()
        self.addCleanup(mock.stop)

    def call(self, name, **args):
        return bridge.handle({"id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})

    def result(self, name, **args):
        result = self.call(name, **args)["result"]
        self.assertFalse(result["isError"])
        body = result["content"][0]["text"]
        self.assertNotIn("private-", body)
        self.assertNotIn("secret", body)
        return json.loads(body)

    def test_metadata(self):
        manifest = json.loads((PLUGIN / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
        market = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
        self.assertNotIn("hooks", manifest)
        self.assertEqual(market["plugins"][0]["name"], manifest["name"])
        self.assertEqual((ROOT / market["plugins"][0]["source"]["path"]).resolve(), ROOT/"plugins/codex-model-guard")
        self.assertTrue((PLUGIN / manifest["interface"]["logo"]).is_file())
        mcp = json.loads((PLUGIN / manifest["mcpServers"]).read_text(encoding="utf-8"))
        bootstrap = mcp["mcpServers"]["model_guard"]["args"][-1]
        for field in (market["name"], manifest["name"], manifest["version"]):
            self.assertIn(field, bootstrap)

    def test_handshake(self):
        response = bridge.handle({"id": 0, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        self.assertEqual(response["result"]["protocolVersion"], "2025-03-26")
        self.assertIsNone(bridge.handle({"method": "notifications/initialized"}))
        tools = bridge.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
        self.assertEqual({t["name"] for t in tools}, {"guard_status", "guard_conversations", "guard_log"})
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools))
        self.panel.assert_not_called()

    def test_status_is_aggregate(self):
        report = self.result("guard_status")
        self.assertEqual(report["活跃"], 2)
        self.assertEqual(report["近一小时检测后已停止"], 1)
        self.assertEqual(report["已确认暂停"], 1)
        self.assertEqual(report["暂停待确认"], 1)
        self.assertNotIn("示例", str(report))

    def test_conversations(self):
        rows = self.result("guard_conversations", query="ALPHA")["对话"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Sol"], "56.0000%")
        self.assertEqual(rows[0]["对话状态"], "已请求暂停")
        self.assertEqual(rows[0]["检测状态"], "正常")
        recent = self.result("guard_conversations", query="最近")["对话"][0]
        self.assertEqual(recent["对话状态"], "已停止")
        self.assertNotIn("预计下次检测", recent)

    def test_recent_log(self):
        rows = self.result("guard_log", query="alpha", limit=1)["记录"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["事件"], "已请求暂停")
        self.assertEqual(rows[0]["时间"], "2026-01-02")
        self.assertEqual(self.result("guard_log", query="other")["记录"], [])

    def test_bad_arguments(self):
        for name, args in [("guard_control", {}), ("guard_status", {"url":"x"}),
                           ("guard_log", {"limit": False}), ("guard_log", {"limit": 51}),
                           ("guard_conversations", {"query": 1})]:
            self.assertEqual(self.call(name, **args)["error"]["code"], -32602)
        self.panel.assert_not_called()

    def test_unavailable(self):
        self.panel.side_effect = TimeoutError("secret")
        result = self.call("guard_status")["result"]
        self.assertTrue(result["isError"])
        self.assertNotIn("secret", str(result))


if __name__ == "__main__":
    unittest.main()
