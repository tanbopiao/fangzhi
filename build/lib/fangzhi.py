#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""方志 fangzhi — 项目上下文志书算子（纯标准库单文件）。

志一项目之名、的、栈与六W（who/what/why/where/when/how），从仓库清单自动
探测可机推槽位，按 17 槽打分定档，并把托管块同步进 CLAUDE.md；附 sha256
信任回执，任何人可复算核验。

灵感致谢：Wolfe-Jam/claude-faf-mcp（.faf 项目上下文思路）。独立重写，
无代码血缘；不使用也不声明 IANA 注册的媒体类型，评分档位为本算子自校准，
不引用上游数值。格式为受限 YAML 子集（嵌套映射、标量、字符串列表、注释）。

CLI:
    fangzhi.py init <dir>      建志（已存在则不动，force 覆盖）
    fangzhi.py auto <dir>      从仓库清单补机推槽位并同步 CLAUDE.md
    fangzhi.py score <dir>     打分（--details 列槽位）
    fangzhi.py sync <dir>      把托管块写入 CLAUDE.md
    fangzhi.py doctor <dir>    列空槽与补法
    fangzhi.py trust <dir>     信任回执（sha256）
    fangzhi.py --mcp           MCP stdio 服务（工具前缀 fangzhi_）
"""

import hashlib
import io
import json
import os
import re
import sys

FORMAT_VERSION = "1.0.0"
ZHI_NAME = "project.fangzhi"
SYNC_BLOCK_BEGIN = "<!-- fangzhi:begin -->"
SYNC_BLOCK_END = "<!-- fangzhi:end -->"

# 17 个计分槽位：project 4 + stack 7 + human_context 6。
SLOTS = (
    [("project", k) for k in ("name", "goal", "main_language", "type")]
    + [("stack", k) for k in ("backend", "api_type", "runtime", "database",
                              "hosting", "build", "cicd")]
    + [("human_context", k) for k in ("who", "what", "why", "where", "when", "how")]
)
HUMAN_SLOTS = {("human_context", k) for k in ("who", "what", "why", "where", "when", "how")}
SLOT_LABEL = {
    ("project", "name"): "项目名", ("project", "goal"): "目标（你的）",
    ("project", "main_language"): "主语言", ("project", "type"): "形态",
    ("stack", "backend"): "后端", ("stack", "api_type"): "接口形态",
    ("stack", "runtime"): "运行时", ("stack", "database"): "数据库",
    ("stack", "hosting"): "托管", ("stack", "build"): "构建",
    ("stack", "cicd"): "持续集成", ("human_context", "who"): "谁用（你的）",
    ("human_context", "what"): "是什么（你的）", ("human_context", "why"): "为何做（你的）",
    ("human_context", "where"): "在哪用（你的）", ("human_context", "when"): "何时起（你的）",
    ("human_context", "how"): "怎么做（你的）",
}
TIER_RED, TIER_YELLOW = 55, 80  # 自校准档位：RED<55≤YELLOW<80≤GREEN


class FangzhiError(Exception):
    pass


# ---------------- 受限 YAML 子集 ----------------

def _scalar(text):
    t = text.strip()
    if not t or t == "null":
        return None
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        return t[1:-1]
    if t in ("true", "false"):
        return t == "true"
    return t


def _split_top(line):
    """按最外层冒号切 key: value；内联 {..} / [..] 与引号内冒号不切。"""
    depth = 0
    quote = ""
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
        elif ch == ":" and depth == 0:
            if i + 1 >= len(line) or line[i + 1] in " \t":
                return line[:i], line[i + 1:]
    return None


def _strip_comment(line):
    """去行内注释：不在引号内的 ' #' 起截断。"""
    quote = ""
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def parse_full(text):
    """解析受限 YAML 子集 → dict。支持嵌套映射、行内列表、行内注释。

    列表一律用行内形式 key: [a, b]；`- ` 块列表不在子集内（本算子写出
    的文件也不会产生），遇到即报错以免静默错读。
    """
    root = {}
    stack = [(-1, root)]
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = _strip_comment(raw).strip()
        if not line:
            continue
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if line.startswith("- "):
            raise FangzhiError("受限子集不支持块列表（- ），请用行内 [a, b]: %r" % raw)
        kv = _split_top(line)
        if kv is None:
            raise FangzhiError("无法解析的行: %r" % raw)
        key, val = kv[0].strip().strip("\"'"), kv[1].strip()
        if val == "":
            child = {}
            parent[key] = child
            stack.append((indent, child))
        elif val == "[]":
            parent[key] = []
        elif val.startswith("[") and val.endswith("]"):
            body = val[1:-1].strip()
            parent[key] = [_scalar(x) for x in body.split(",")] if body else []
        else:
            parent[key] = _scalar(val)
    return root


def _fmt_scalar(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    s = str(v)
    if s == "" or any(c in s for c in ":#{}[],&*?|-<>!=%@`\"'\n") or s != s.strip():
        return json.dumps(s, ensure_ascii=False)
    return s


def dump(data):
    """序列化回受限 YAML 子集（嵌套映射 + 行内列表）。"""
    out = io.StringIO()

    def emit(obj, depth):
        pad = "  " * depth
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, dict):
                    out.write("%s%s:\n" % (pad, k))
                    emit(v, depth + 1)
                elif isinstance(v, list):
                    out.write("%s%s: [%s]\n" % (pad, k, ", ".join(_fmt_scalar(x) for x in v)))
                else:
                    out.write("%s%s: %s\n" % (pad, k, _fmt_scalar(v)))
    emit(data, 0)
    return out.getvalue()


# ---------------- 志书读写 ----------------

def zhi_path(d):
    return os.path.join(d, ZHI_NAME)


def load_zhi(d):
    p = zhi_path(d)
    if not os.path.isfile(p):
        raise FangzhiError("未找到 %s，先 fangzhi init" % ZHI_NAME)
    with io.open(p, encoding="utf-8") as f:
        data = parse_full(f.read())
    if not isinstance(data.get("project"), dict) or not isinstance(data.get("stack"), dict):
        raise FangzhiError("%s 缺 project/stack 节，不是有效志书" % ZHI_NAME)
    data.setdefault("human_context", {})
    return data


def slot_value(data, section, key):
    v = data.get(section, {}).get(key)
    if v is None or v == "slotignored":
        return v
    return v


def slot_state(data, section, key):
    """populated / empty / slotignored。"""
    v = data.get(section, {}).get(key)
    if v == "slotignored":
        return "slotignored"
    return "populated" if v not in (None, "") else "empty"


def score_zhi(data):
    states = [(s, k, slot_state(data, s, k)) for s, k in SLOTS]
    active = [x for x in states if x[2] != "slotignored"]
    filled = [x for x in active if x[2] == "populated"]
    pct = int(round(100.0 * len(filled) / len(active))) if active else 0
    tier = "GREEN" if pct >= TIER_YELLOW else ("YELLOW" if pct >= TIER_RED else "RED")
    return {"score": pct, "tier": tier,
            "populated": len(filled), "active_slots": len(active),
            "total_slots": len(SLOTS)}


def trust_receipt(data, base_dir):
    s = score_zhi(data)
    projection = json.dumps(
        {"format": "fangzhi-parity/v1", "project": data.get("project", {}).get("name"),
         "score": s["score"], "tier": s["tier"],
         "populated": s["populated"], "active_slots": s["active_slots"]},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return {"algorithm": "sha256", "parity_hash": hashlib.sha256(projection.encode("utf-8")).hexdigest(),
            "projection": projection, "score": s}


# ---------------- 仓库探测 ----------------

def _read_json(path):
    try:
        with io.open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _read_text(path, limit=200000):
    try:
        with io.open(path, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return None


def detect(d):
    """从仓库清单机推槽位；只给建议，不覆盖已有值。返回 {section.key: value}。"""
    found = {}
    pkg = _read_json(os.path.join(d, "package.json"))
    pyproject = _read_text(os.path.join(d, "pyproject.toml"))
    readme = None
    for rn in ("README.md", "README.rst", "README.txt", "readme.md"):
        readme = _read_text(os.path.join(d, rn))
        if readme:
            break

    def put(section, key, value):
        if value:
            found.setdefault("%s.%s" % (section, key), str(value))

    if pkg:
        put("project", "name", pkg.get("name"))
        put("project", "main_language", "TypeScript" if pkg.get("devDependencies", {}).get("typescript") else "JavaScript")
        put("stack", "runtime", "Node.js")
        scripts = pkg.get("scripts") or {}
        for s in ("build", "test", "lint"):
            if s in scripts:
                put("stack", "build", scripts[s]) if s == "build" else None
        for dep, label in (("express", "Express"), ("fastapi", "FastAPI"), ("next", "Next.js")):
            if dep in (pkg.get("dependencies") or {}):
                put("stack", "backend", label)
        if pkg.get("description"):
            put("human_context", "what", pkg["description"])
    if pyproject:
        m = re.search(r'^name\s*=\s*"([^"]+)"', pyproject, re.M)
        put("project", "name", m.group(1) if m else None)
        put("project", "main_language", "Python")
        put("stack", "runtime", "Python")
        m = re.search(r'^build\s*=\s*"([^"]+)"', pyproject, re.M)
        put("stack", "build", m.group(1) if m else "setuptools")
    if os.path.isfile(os.path.join(d, "go.mod")):
        put("project", "main_language", "Go")
        put("stack", "runtime", "Go")
    if os.path.isfile(os.path.join(d, "Cargo.toml")):
        put("project", "main_language", "Rust")
        put("stack", "runtime", "Rust")
    if os.path.isdir(os.path.join(d, ".github", "workflows")):
        put("stack", "cicd", "GitHub Actions")
    if readme:
        for line in readme.splitlines():
            line = line.strip().lstrip("#").strip()
            if line:
                put("project", "goal", line[:120])
                break
    return found


def init_zhi(d, force=False):
    p = zhi_path(d)
    if os.path.isfile(p) and not force:
        return {"created": False, "path": p, "note": "已存在，未改动（force 覆盖）"}
    if os.path.isfile(p) and force:
        os.rename(p, p + ".bak")
    skeleton = {
        "fangzhi_version": FORMAT_VERSION,
        "project": {"name": None,
                    "goal": None, "main_language": None, "type": None},
        "stack": {k: None for _, k in SLOTS if _ == "stack"},
        "human_context": {k: None for _, k in SLOTS if _ == "human_context"},
    }
    with io.open(p, "w", encoding="utf-8") as f:
        f.write(dump(skeleton))
    data = load_zhi(d)
    # 建志即做一次机推探测（对齐上游 faf_init：detect name/language/stack）
    for dotted, val in detect(d).items():
        section, key = dotted.split(".", 1)
        if (section, key) in SLOTS and slot_state(data, section, key) == "empty":
            data[section][key] = val
    if slot_state(data, "project", "name") == "empty":
        data["project"]["name"] = os.path.basename(os.path.abspath(d)) or "unnamed"
    with io.open(p, "w", encoding="utf-8") as f:
        f.write(dump(data))
    data = load_zhi(d)
    s = score_zhi(data)
    return {"created": True, "path": p, "score": s,
            "birth_hash": trust_receipt(data, d)["parity_hash"]}


def auto_fill(d):
    before = load_zhi(d)
    found = detect(d)
    filled = []
    for dotted, val in sorted(found.items()):
        section, key = dotted.split(".", 1)
        if (section, key) not in SLOTS:
            continue
        if slot_state(before, section, key) == "empty":
            before.setdefault(section, {})[key] = val
            filled.append(dotted)
    with io.open(zhi_path(d), "w", encoding="utf-8") as f:
        f.write(dump(before))
    s = score_zhi(load_zhi(d))
    return {"filled": filled, "score": s, "human_left": sorted(
        "%s.%s" % (s2, k) for s2, k in SLOTS
        if (s2, k) in HUMAN_SLOTS and slot_state(before, s2, k) == "empty")}


# ---------------- CLAUDE.md 托管块 ----------------

def sync_block(d):
    data = load_zhi(d)
    s = score_zhi(data)
    lines = [SYNC_BLOCK_BEGIN, "<!-- 由方志 fangzhi 托管；手改会被下次 sync 覆盖 -->",
             "# 项目方志（%d%%，%s）" % (s["score"], s["tier"]), ""]
    p = data.get("project", {})
    lines.append("- **项目**：%s" % p.get("name", "?"))
    if p.get("goal"):
        lines.append("- **目标**：%s" % p["goal"])
    if p.get("main_language"):
        lines.append("- **主语言**：%s" % p["main_language"])
    stack_pairs = ["%s=%s" % (k, v) for k, v in sorted(data.get("stack", {}).items())
                   if v and v != "slotignored"]
    if stack_pairs:
        lines.append("- **栈**：%s" % "；".join(stack_pairs))
    hc = data.get("human_context", {})
    six = [(k, hc.get(k)) for k in ("who", "what", "why", "where", "when", "how")]
    six_pairs = ["%s:%s" % (k, v) for k, v in six if v]
    if six_pairs:
        lines.append("- **六W**：%s" % "；".join(six_pairs))
    lines += ["", SYNC_BLOCK_END, ""]
    block = "\n".join(lines)

    cm = os.path.join(d, "CLAUDE.md")
    existing = _read_text(cm) or ""
    pattern = re.compile(re.escape(SYNC_BLOCK_BEGIN) + r".*?" + re.escape(SYNC_BLOCK_END) + r"\n?", re.S)
    if pattern.search(existing):
        new = pattern.sub(block, existing)
        changed = new != existing
    else:
        new = (existing.rstrip("\n") + "\n\n" + block) if existing.strip() else block
        changed = True
    with io.open(cm, "w", encoding="utf-8") as f:
        f.write(new)
    return {"path": cm, "changed": changed, "score": s}


def doctor(d):
    data = load_zhi(d)
    rows = []
    for s, k in SLOTS:
        st = slot_state(data, s, k)
        if st == "populated":
            continue
        if st == "slotignored":
            rows.append({"slot": "%s.%s" % (s, k), "state": "slotignored",
                         "advice": "不适用已标忽略，不计分"})
        else:
            who = "你回答（fangzhi auto 不代答）" if (s, k) in HUMAN_SLOTS else "仓库清单可机推，跑 fangzhi auto"
            rows.append({"slot": "%s.%s" % (s, k), "state": "empty", "advice": who})
    return {"empty_or_ignored": rows, "score": score_zhi(data)}


# ---------------- MCP stdio ----------------

TOOLS = [
    {"name": "fangzhi_init", "description": "在目录建 project.fangzhi 志书骨架并给出出生分。",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}},
                     "required": []}},
    {"name": "fangzhi_auto", "description": "从仓库清单（package.json/pyproject.toml/README 等）补机推槽位并同步 CLAUDE.md。",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": []}},
    {"name": "fangzhi_score", "description": "17 槽打分与档位；details=true 列槽位明细。",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "details": {"type": "boolean"}}, "required": []}},
    {"name": "fangzhi_sync", "description": "把方志托管块写入 CLAUDE.md（幂等）。",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": []}},
    {"name": "fangzhi_trust", "description": "给出志书信任回执（sha256 可复算）。",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": []}},
]


def _tool_dispatch(name, args):
    d = args.get("path") or os.getcwd()
    if name == "fangzhi_init":
        return init_zhi(d, force=bool(args.get("force")))
    if name == "fangzhi_auto":
        return auto_fill(d)
    if name == "fangzhi_score":
        data = load_zhi(d)
        s = score_zhi(data)
        if args.get("details"):
            s["slots"] = [{"slot": "%s.%s" % (a, b), "state": slot_state(data, a, b)} for a, b in SLOTS]
        return s
    if name == "fangzhi_sync":
        return sync_block(d)
    if name == "fangzhi_trust":
        return trust_receipt(load_zhi(d), d)
    raise ValueError("unknown tool: %s" % name)


def mcp_serve():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            print(json.dumps({"jsonrpc": "2.0", "id": None,
                              "error": {"code": -32700, "message": "Parse error"}}), flush=True)
            continue
        rid = req.get("id")
        method = req.get("method", "")
        if method == "initialize":
            resp = {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": req.get("params", {}).get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "fangzhi", "version": FORMAT_VERSION}}}
        elif method == "tools/list":
            resp = {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
        elif method == "tools/call":
            params = req.get("params") or {}
            try:
                out = _tool_dispatch(params.get("name", ""), params.get("args") or {})
                resp = {"jsonrpc": "2.0", "id": rid, "result": {
                    "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}}
            except FangzhiError as e:
                resp = {"jsonrpc": "2.0", "id": rid, "result": {
                    "isError": True, "content": [{"type": "text", "text": str(e)}]}}
            except Exception as e:  # noqa: BLE001
                resp = {"jsonrpc": "2.0", "id": rid, "error": {"code": -32603, "message": str(e)}}
        elif method.startswith("notifications/"):
            continue
        else:
            resp = {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32601, "message": "Method not found"}}
        print(json.dumps(resp, ensure_ascii=False), flush=True)


# ---------------- CLI ----------------

def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    if "--mcp" in argv:
        mcp_serve()
        return 0
    cmds = ("init", "auto", "score", "sync", "doctor", "trust")
    if len(argv) < 2 or argv[1] not in cmds:
        print(__doc__)
        return 2
    cmd, d = argv[1], (argv[2] if len(argv) > 2 else os.getcwd())
    try:
        if cmd == "init":
            out = init_zhi(d, force="--force" in argv)
        elif cmd == "auto":
            out = auto_fill(d)
        elif cmd == "score":
            data = load_zhi(d)
            out = score_zhi(data)
            if "--details" in argv:
                out["slots"] = [{"slot": "%s.%s" % (a, b), "state": slot_state(data, a, b)} for a, b in SLOTS]
        elif cmd == "sync":
            out = sync_block(d)
        elif cmd == "doctor":
            out = doctor(d)
        else:
            out = trust_receipt(load_zhi(d), d)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    except FangzhiError as e:
        print("错误：%s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
