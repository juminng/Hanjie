"""字形层依赖：fontTools（P4a 必需）、ezdxf（DXF 校验，测试期）。

依赖装在隔离目录（`%LOCALAPPDATA%\\hj-toolchain\\pylibs`），不进系统 site-packages；
`HJ_PYLIBS` 环境变量可覆盖。缺依赖时报一条能照着做的错误，而不是 ImportError 堆栈。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from ..errors import HJError

PACKAGE = "fonttools ezdxf"


def libs_dir() -> Path:
    env = os.environ.get("HJ_PYLIBS")
    if env:
        return Path(env)
    local = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(local) / "hj-toolchain" / "pylibs"


def ensure_path() -> None:
    path = libs_dir()
    if path.is_dir() and str(path) not in sys.path:
        sys.path.append(str(path))


def _missing(name: str) -> HJError:
    return HJError(
        f"缺少依赖 {name}：请执行\n"
        f"  python -m pip install --target \"{libs_dir()}\" {PACKAGE}\n"
        f"或设置 HJ_PYLIBS 指向已安装目录"
    )


def font_tools():
    ensure_path()
    try:
        import fontTools  # noqa: F401
        from fontTools.pens.recordingPen import RecordingPen
        from fontTools.ttLib import TTFont
    except ImportError:
        raise _missing("fontTools") from None
    return TTFont, RecordingPen


def ezdxf_mod():
    ensure_path()
    try:
        import ezdxf
    except ImportError:
        raise _missing("ezdxf") from None
    return ezdxf


def versions() -> dict[str, str]:
    out: dict[str, str] = {}
    ensure_path()
    try:
        import fontTools

        out["fonttools"] = fontTools.version
    except ImportError:
        out["fonttools"] = "缺失"
    try:
        import ezdxf

        out["ezdxf"] = ezdxf.__version__
    except ImportError:
        out["ezdxf"] = "缺失"
    return out
