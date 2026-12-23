# AGENTS.md — 给智能体的仓库说明

**fangzhi**：方志 fangzhi 志一项目之全貌：名、的、栈与六W（who/what/why/where/when/how）。灵感致谢 Wolfe-Jam/claude-faf-mcp（MIT），独立重写无代码血缘。

## 仓库结构

- `fangzhi.py（单文件主体：志书＋评分＋机推＋托管块＋MCP）`
- `test_fangzhi.py（21 项红蓝自攻）`
- `pyproject.toml`

## 常用命令

```bash
pip install fangzhi
python3 fangzhi.py init .      # 建志（已存在不动；--force 覆盖并留 .bak）
python3 fangzhi.py auto .      # 机推补槽并同步
python3 fangzhi.py score .     # 打分；--details 列 17 槽明细
python3 fangzhi.py trust .     # sha256 信任回执（可复算核验）
python3 fangzhi.py --mcp       # MCP stdio 服务
```

## 自检

```bash
python3 test_fangzhi.py
```

## 约定

- 修改代码后先跑自检再提交；自检命令见上。
- 只注入缺失项，已有内容只增不改不删。
- 公开仓不含凭据、内部标识与数据目录；push 前核对 `git status`。

## 归属与上游

灵感致谢 Wolfe-Jam/claude-faf-mcp（MIT）；独立重写，无代码血缘。

## 给智能体的提示

- 本仓定位与用法以 README 为准；接入步骤见 `docs/agent-setup.md`；声称与对账见 `docs/EVIDENCE.md`。
