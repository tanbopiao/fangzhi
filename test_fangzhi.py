#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""方志 fangzhi 红蓝自攻测试。python3 test_fangzhi.py → 全绿退出 0。"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fangzhi as fz


class TestYamlSubset(unittest.TestCase):
    def test_roundtrip_nested(self):
        d = {"a": {"b": "x", "c": None}, "e": "hello world", "f": True}
        self.assertEqual(fz.parse_full(fz.dump(d)), d)

    def test_inline_list(self):
        d = {"tags": ["Python", "MCP"], "empty": []}
        text = fz.dump(d)
        self.assertIn("tags: [Python, MCP]", text)
        self.assertEqual(fz.parse_full(text), d)

    def test_comment_and_quotes(self):
        text = "# 注释行\nproject:\n  name: \"my: proj\"  # 行内注释\n  n: 3\n"
        out = fz.parse_full(text)
        self.assertEqual(out["project"]["name"], "my: proj")

    def test_colon_in_value(self):
        out = fz.parse_full("stack:\n  build: python -m build\n")
        self.assertEqual(out["stack"]["build"], "python -m build")

    def test_block_list_rejected(self):
        with self.assertRaises(fz.FangzhiError):
            fz.parse_full("tags:\n  - a\n  - b\n")

    def test_bad_line_rejected(self):
        with self.assertRaises(fz.FangzhiError):
            fz.parse_full("just a line without colon\n")

    def test_crlf(self):
        self.assertEqual(fz.parse_full("a:\r\n  b: 1\r\n"), {"a": {"b": "1"}})


class TestScore(unittest.TestCase):
    def _data(self, **overrides):
        base = {
            "project": {"name": "p", "goal": "g", "main_language": "Python", "type": "cli"},
            "stack": {k: "v" for _, k in fz.SLOTS if _ == "stack"},
            "human_context": {k: "v" for _, k in fz.SLOTS if _ == "human_context"},
        }
        for dotted, val in overrides.items():
            s, k = dotted.split(".", 1)
            base[s][k] = val
        return base

    def test_full_score_green(self):
        s = fz.score_zhi(self._data())
        self.assertEqual(s["score"], 100)
        self.assertEqual(s["tier"], "GREEN")

    def test_empty_score_red(self):
        s = fz.score_zhi({"project": {}, "stack": {}, "human_context": {}})
        self.assertEqual(s["score"], 0)
        self.assertEqual(s["tier"], "RED")

    def test_slotignored_excluded(self):
        d = self._data(**{"stack.database": "slotignored", "stack.hosting": "slotignored"})
        s = fz.score_zhi(d)
        self.assertEqual(s["active_slots"], 15)
        self.assertEqual(s["score"], 100)

    def test_yellow_band(self):
        d = self._data()
        for k in ("who", "what", "why", "where", "when", "how"):
            d["human_context"][k] = None  # 清空 6 槽 → 11/17 ≈ 65%
        s = fz.score_zhi(d)
        self.assertEqual(s["tier"], "YELLOW")
        self.assertEqual(s["populated"], 11)


class TestLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _pkg(self, name="demo-api", desc="A demo service"):
        with open(os.path.join(self.tmp, "package.json"), "w") as f:
            json.dump({"name": name, "description": desc,
                       "scripts": {"build": "tsc"},
                       "dependencies": {"express": "^4"}}, f)

    def test_init_auto_score_sync(self):
        # 先建志（空目录）：名字按目录名预填
        r = fz.init_zhi(self.tmp)
        self.assertTrue(r["created"])
        self.assertGreater(r["score"]["score"], 0)
        # 二次 init 不覆盖
        r2 = fz.init_zhi(self.tmp)
        self.assertFalse(r2["created"])
        # 后补仓库清单，auto 只补空槽、不覆盖已有值
        self._pkg()
        a = fz.auto_fill(self.tmp)
        self.assertNotIn("project.name", a["filled"])  # 已有值保持
        self.assertIn("stack.build", a["filled"])
        self.assertIn("human_context.what", a["filled"])  # description 机推
        self.assertEqual(len(a["human_left"]), 5)  # 六W 只剩 5 个留给用户
        self.assertIn("human_context.who", a["human_left"])
        s = fz.score_zhi(fz.load_zhi(self.tmp))
        self.assertGreaterEqual(s["score"], r["score"]["score"])
        sync = fz.sync_block(self.tmp)
        self.assertTrue(sync["changed"])
        cm = open(os.path.join(self.tmp, "CLAUDE.md"), encoding="utf-8").read()
        self.assertIn(fz.SYNC_BLOCK_BEGIN, cm)
        self.assertIn("tsc", cm)
        # 幂等：再 sync 不再变更
        sync2 = fz.sync_block(self.tmp)
        self.assertFalse(sync2["changed"])

    def test_init_detects_manifest(self):
        self._pkg(name="demo-api")
        r = fz.init_zhi(self.tmp)
        data = fz.load_zhi(self.tmp)
        self.assertEqual(data["project"]["name"], "demo-api")
        self.assertEqual(data["stack"]["runtime"], "Node.js")
        self.assertGreater(r["score"]["score"], 0)

    def test_sync_existing_claude_md_preserved(self):
        fz.init_zhi(self.tmp)
        with open(os.path.join(self.tmp, "CLAUDE.md"), "w", encoding="utf-8") as f:
            f.write("# 我的手写说明\n\n保持原样。\n")
        fz.sync_block(self.tmp)
        cm = open(os.path.join(self.tmp, "CLAUDE.md"), encoding="utf-8").read()
        self.assertIn("我的手写说明", cm)
        self.assertIn(fz.SYNC_BLOCK_END, cm)
        self.assertLess(cm.index("我的手写说明"), cm.index(fz.SYNC_BLOCK_BEGIN))

    def test_force_backup(self):
        fz.init_zhi(self.tmp)
        r = fz.init_zhi(self.tmp, force=True)
        self.assertTrue(r["created"])
        self.assertTrue(os.path.isfile(fz.zhi_path(self.tmp) + ".bak"))

    def test_missing_zhi_rejected(self):
        with self.assertRaises(fz.FangzhiError):
            fz.load_zhi(self.tmp)

    def test_invalid_zhi_rejected(self):
        with open(fz.zhi_path(self.tmp), "w") as f:
            f.write("random: yes\n")
        with self.assertRaises(fz.FangzhiError):
            fz.load_zhi(self.tmp)

    def test_trust_deterministic(self):
        fz.init_zhi(self.tmp)
        r1 = fz.trust_receipt(fz.load_zhi(self.tmp), self.tmp)
        r2 = fz.trust_receipt(fz.load_zhi(self.tmp), self.tmp)
        self.assertEqual(r1["parity_hash"], r2["parity_hash"])
        import hashlib
        self.assertEqual(hashlib.sha256(r1["projection"].encode("utf-8")).hexdigest(),
                         r1["parity_hash"])

    def test_doctor_lists_empty(self):
        fz.init_zhi(self.tmp)
        doc = fz.doctor(self.tmp)
        slots = {r["slot"] for r in doc["empty_or_ignored"]}
        self.assertIn("human_context.who", slots)
        self.assertTrue(all("auto 不代答" not in r["advice"] or "你回答" in r["advice"]
                            for r in doc["empty_or_ignored"]))


class TestMcpRoundTrip(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _rpc(self, proc, payload):
        proc.stdin.write((json.dumps(payload) + "\n").encode())
        proc.stdin.flush()
        line = proc.stdout.readline()
        return json.loads(line)

    def test_initialize_list_call_and_errors(self):
        proc = subprocess.Popen(
            [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "fangzhi.py"), "--mcp"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            r = self._rpc(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                 "params": {"protocolVersion": "2024-11-05"}})
            self.assertEqual(r["result"]["serverInfo"]["name"], "fangzhi")
            r = self._rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            names = {t["name"] for t in r["result"]["tools"]}
            self.assertEqual(names, {"fangzhi_init", "fangzhi_auto", "fangzhi_score",
                                     "fangzhi_sync", "fangzhi_trust"})
            r = self._rpc(proc, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                 "params": {"name": "fangzhi_init", "args": {"path": self.tmp}}})
            self.assertNotIn("isError", r["result"])
            # 工具级错误：空目录缺志书 → isError 而非崩溃
            empty = tempfile.mkdtemp()
            try:
                r = self._rpc(proc, {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                                     "params": {"name": "fangzhi_score", "args": {"path": empty}}})
                self.assertTrue(r["result"].get("isError"))
            finally:
                shutil.rmtree(empty, ignore_errors=True)
            # unknown tool
            r = self._rpc(proc, {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                                 "params": {"name": "nope", "args": {}}})
            self.assertEqual(r["error"]["code"], -32603)
            # unknown method
            r = self._rpc(proc, {"jsonrpc": "2.0", "id": 6, "method": "no/such"})
            self.assertEqual(r["error"]["code"], -32601)
            # parse error
            proc.stdin.write(b"not json\n")
            proc.stdin.flush()
            r = json.loads(proc.stdout.readline())
            self.assertEqual(r["error"]["code"], -32700)
        finally:
            proc.kill()

    def test_cli_smoke(self):
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fangzhi.py")
        r = subprocess.run([sys.executable, p, "init", self.tmp],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertTrue(out["created"])
        r2 = subprocess.run([sys.executable, p, "score", self.tmp, "--details"],
                            capture_output=True, text=True)
        self.assertEqual(r2.returncode, 0)
        self.assertEqual(len(json.loads(r2.stdout)["slots"]), 17)
        # 错误路径 rc=1
        empty = tempfile.mkdtemp()
        r3 = subprocess.run([sys.executable, p, "score", empty],
                            capture_output=True, text=True)
        self.assertEqual(r3.returncode, 1)
        shutil.rmtree(empty, ignore_errors=True)
        # 未知子命令 rc=2
        r4 = subprocess.run([sys.executable, p, "bogus"], capture_output=True, text=True)
        self.assertEqual(r4.returncode, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
