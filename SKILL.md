---
name: fangzhi
description: 项目上下文志书算子：给项目建 project.fangzhi 志书，17 槽评分定档（RED/YELLOW/GREEN）、仓库清单机推补槽、CLAUDE.md 托管块幂等同步、sha256 信任回执，CLI 与 MCP stdio 双形态。需要让智能体快速掌握项目全貌时使用。
---

# fangzhi

方志 fangzhi 志一项目之全貌：名、的、栈与六W（who/what/why/where/when/how）。灵感致谢 Wolfe-Jam/claude-faf-mcp（MIT），独立重写无代码血缘。

## 何时使用

- 需要给项目建一份机器可读的上下文志书并打分定档
- 需要从 package.json/pyproject.toml/README/go.mod/Cargo.toml/GitHub Actions 机推槽位
- 需要把项目上下文幂等同步进 CLAUDE.md 并可复算信任回执

## 最小用法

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
