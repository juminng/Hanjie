"""用 dulwich 建立汉界 git 仓库：基线提交 + v1.0-softreg 标签。"""
from __future__ import annotations

import time
from pathlib import Path

from dulwich import porcelain
from dulwich.repo import Repo

ROOT = Path(r"E:\deepseek_r1\汉界")

GITIGNORE = """\
# 生成产物与缓存不入库
build/
__pycache__/
*.pyc
*.pyd
.pytest_cache/
.venv/
*.egg-info/
"""


def main():
    if not (ROOT / ".git").exists():
        porcelain.init(str(ROOT))
    repo = Repo(str(ROOT))
    print("仓库已初始化:", (ROOT / ".git").exists())
    (ROOT / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    porcelain.add(repo, paths=[str(ROOT)])
    print("add 完成")
    commit = porcelain.commit(
        repo,
        message="汉界 V1.0 登记基线（内部记录 v1.42）\n\n三专家复盘（架构师/龙锋/北大博导）修复后：\n"
                "- 安全修复 A9-A16（.hjz 穿越/跳寄越界/印符代理区/hjcode 截断流/.str 换行/整数边界）\n"
                "- 239 项测试全绿；spec/isa.md 冻结；登记口径统一\n"
                "- 六份软著登记材料 + 三语词法总表 v4 + 提示词库 v1",
        author=b"Shen Yan <shenyan@hanjie.local>",
        committer=b"Shen Yan <shenyan@hanjie.local>",
    )
    print("提交:", commit[:12])
    porcelain.tag_create(repo, b"v1.0-softreg", commit)
    print("标签: v1.0-softreg →", commit[:12])
    # 复核
    print("HEAD:", repo.head().decode()[:12])
    print("refs:", {k.decode(): v.decode()[:12] for k, v in repo.refs.as_dict().items()})
    n = 0
    for entry in repo[commit].tree.iteritems():
        n += 1
    print("提交树条目:", n)


if __name__ == "__main__":
    main()
