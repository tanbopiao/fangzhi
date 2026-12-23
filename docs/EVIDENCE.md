# EVIDENCE · 声称即对账

## 声称即对账表

| 产品声称 | 证据类型 | 如何复现 | 预期结果 |
| --- | --- | --- | --- |
| 17 槽评分定档（RED<55≤YELLOW<80≤GREEN），六W 视为只有人能答的槽位，机推永不代答 | 功能实测 | python3 fangzhi.py score . --details | 17 槽明细与档位输出，人工槽不被机推覆盖 |
| 从仓库清单自动探测可机推槽位（package.json/pyproject.toml/README/go.mod/Cargo.toml/GitHub Actions） | 功能实测 | python3 fangzhi.py auto . 后查看志书 | 空槽被补齐，已有值不被覆盖 |
| CLAUDE.md 托管块幂等同步；sha256 信任回执可复算核验 | 功能实测 | python3 fangzhi.py sync . && python3 fangzhi.py trust . | 重复 sync 不重复写入；回执哈希与文件一致 |
| 21 项红蓝自攻全绿 | 自测脚本 | python3 test_fangzhi.py | 全部用例通过，退出码 0 |

> 性能与规模数字以本机重跑为准；本表不承诺跨机一致的具体数值。

## 一键复现

```bash
pip install fangzhi
python3 test_fangzhi.py
```

## 回链

维护者站点与成果总册：[huodouai.com](https://huodouai.com)