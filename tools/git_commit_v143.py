"""追加 v1.43 决策记录并提交 git。"""
import time
from pathlib import Path

from dulwich import porcelain
from dulwich.repo import Repo

ROOT = Path(r"E:\deepseek_r1\汉界")

changelog = ROOT / "docs" / "决策记录.md"
s = changelog.read_text(encoding="utf-8").rstrip()
s += "\n- v1.43 三项批准项落地：①git 仓库基线提交（commit " \
     "cd08dfc303ba，tag v1.0-softreg，build/ 不入库）；②字节码格式升 v2" \
     "（头部 CRC32 + 池哈希，v1 兼容读，篡改即拒）；③新增立即数算术指令" \
     "加即/减即/乘即（0x2D–0x2F + 宽 0xAD–0xAF，有符号 imm9）；" \
     "④分发索引 Ed25519 签名（cryptography 签发 + 纯 Python 内置验签，篡改拒绝）；" \
     "⑤开发署名改为「Deepseek,东南醉逍遥」（源程序首页与说明书扉页）。测试 239 → 248 全绿。\n"
changelog.write_text(s, encoding="utf-8")

repo = Repo(str(ROOT))
porcelain.add(repo, paths=[str(ROOT)])
commit = porcelain.commit(
    repo,
    message="v1.43 字节码 v2 + 立即数算术 + 分发签名 + 署名修订\n\n"
            "- 字节码格式升 v2：头部 CRC32 + 常量池哈希，v1 兼容读，篡改即拒\n"
            "- 新增 加即/减即/乘即（0x2D–0x2F + 宽 0xAD–0xAF，有符号 imm9）\n"
            "- 分发索引 Ed25519 签名：cryptography 签发，内置纯 Python 验签\n"
            "- 开发署名改为 Deepseek,东南醉逍遥（源程序首页、说明书扉页）\n"
            "- 测试 248 项全绿",
    author=b"Shen Yan <shenyan@hanjie.local>",
    committer=b"Shen Yan <shenyan@hanjie.local>",
)
print("提交:", commit[:12])
