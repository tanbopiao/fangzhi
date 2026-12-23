<!-- mcp-name: io.github.tanbopiao/fangzhi -->
# 方志 fangzhi

> 志乃史体。——章学诚《文史通义》。方志者，一方之全史；本项目志一项目之全貌：
> 名、的、栈与六W（who / what / why / where / when / how）。

**方志 fangzhi** 是项目上下文志书算子：给项目建一本 `project.fangzhi` 志书，
从仓库清单（package.json / pyproject.toml / README / go.mod / Cargo.toml /
GitHub Actions）自动探测可机推的槽位，按 **17 槽**打分定档（RED / YELLOW /
GREEN），把托管块同步进 `CLAUDE.md`，并给出可复算的 sha256 信任回执。
纯标准库单文件，CLI 与 MCP stdio 双形态。

## 名字出处

「方志」取中国地方志传统——志一方之山川人物；本项目志一项目之名、的、栈、六W。
评分档位阈值（RED<55≤YELLOW<80≤GREEN）为本算子自校准，不引用任何上游数值。

## 上游取舍（独立重写，无代码血缘）

灵感致谢 [Wolfe-Jam/claude-faf-mcp](https://github.com/Wolfe-Jam/claude-faf-mcp)
（MIT，项目上下文 MCP 编排层）。本项目只借鉴其「项目上下文文件＋槽位评分＋
同步托管块」的思路，其余全部独立重写：

- **引擎依赖不做**：上游 MCP 层包裹 faf-cli 引擎；本算子把探测、评分、同步
  全部内置在单文件里，零外部依赖。
- **IANA 媒体类型不声明**：上游格式注册为 `application/vnd.faf+yaml`；本项目
  使用自己的受限 YAML 子集（嵌套映射＋行内列表＋行内注释），不使用也不声明
  该注册类型，文件名与模式均不同（`project.fangzhi`）。
- **块列表不支持**：受限子集只收行内列表 `key: [a, b]`，遇 `- ` 块列表显式
  报错，不静默错读。
- **评分口径自校准**：17 槽＝project 4＋stack 7＋human_context 6；六W 视为
  「只有人能答」的槽位，机推永不代答。
- 上游的多目标同步（Cursor/Gemini/MEMORY.md）、trust parity 服务器、agent
  card 等外围不做。

## 用法

```bash
python3 fangzhi.py init <dir>      # 建志（已存在不动；--force 覆盖并留 .bak）
python3 fangzhi.py auto <dir>      # 从仓库清单补空槽（不覆盖已有值）并同步
python3 fangzhi.py score <dir>     # 打分；--details 列 17 槽明细
python3 fangzhi.py sync <dir>      # 托管块写入 CLAUDE.md（幂等）
python3 fangzhi.py doctor <dir>    # 列空槽与补法
python3 fangzhi.py trust <dir>     # sha256 信任回执（可复算核验）
python3 fangzhi.py --mcp           # MCP stdio 服务
```

MCP 客户端配置（Claude Desktop / 任何 stdio 客户端）：

```json
{
  "mcpServers": {
    "fangzhi": {
      "command": "python3",
      "args": ["/path/to/fangzhi.py", "--mcp"]
    }
  }
}
```

五个工具：`fangzhi_init` / `fangzhi_auto` / `fangzhi_score` / `fangzhi_sync` /
`fangzhi_trust`。

## Agent 一键接入

```bash
pip install fangzhi
```

- 自装手册：[docs/agent-setup.md](docs/agent-setup.md)
- 技能卡：[SKILL.md](SKILL.md)

## 三步上手

1. 在项目根目录跑 `python3 fangzhi.py init .` —— 得到志书与出生分；
2. 跑 `python3 fangzhi.py auto .` —— 机推槽位补齐，托管块进 `CLAUDE.md`；
3. 跑 `python3 fangzhi.py doctor .` —— 按提示补六W（只有你能答的部分），
   分数上去后 `trust` 出回执存档。

**卡点指引**：
- 报「未找到 project.fangzhi」→ 先 `init`；
- 分数不涨 → 六W 是人槽，`auto` 不代答，手工编辑 `project.fangzhi` 或走
  `doctor` 看每槽补法；
- `CLAUDE.md` 手改被覆盖 → 托管块以 `fangzhi:begin/end` 为界，块外内容永不
  触碰；想改块内请改志书再 `sync`。

## 如实边界

- 受限 YAML 子集：不支块列表、多行字符串、锚点引用；志书由本算子写出时无
  此问题，手写志书需遵守子集。
- 探测覆盖 package.json / pyproject.toml / README / go.mod / Cargo.toml /
  .github/workflows；其他栈（PHP、Java 等）只给目录名兜底，六W 需手填。
- 评分为槽位覆盖率，不代表项目质量；档位阈值是自校准约定。

## 自测

```bash
python3 test_fangzhi.py    # 21 项红蓝自攻
```

## LICENSE

MIT
