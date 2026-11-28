"""提交 v1.44：申请表著作权人实名化。"""
from pathlib import Path

from dulwich import porcelain
from dulwich.repo import Repo

ROOT = Path(r"E:\deepseek_r1\汉界")
IDENT = "张峻铭 <1083936140@qq.com>".encode("utf-8")

changelog = ROOT / "docs" / "决策记录.md"
s = changelog.read_text(encoding="utf-8").rstrip()
s += "\n- v1.44 申请表著作权人实名化：02 填「张峻铭」+ 联系方式 1083936140@qq.com，08 合规报告同步（待补 3 项 → 2 项；主体适格转「满足」；版本库留痕转「已建立」）。\n"
changelog.write_text(s, encoding="utf-8")

repo = Repo(str(ROOT))
porcelain.add(repo, paths=[str(ROOT)])
commit = porcelain.commit(
    repo,
    message="v1.44 申请表著作权人实名化\n\n"
            "- 02 申请表：著作权人=张峻铭，联系方式=1083936140@qq.com\n"
            "- 08 合规报告同步：主体适格满足、待补 3 项→2 项、版本库留痕已建立",
    author=IDENT,
    committer=IDENT,
)
print("提交:", commit[:12])
