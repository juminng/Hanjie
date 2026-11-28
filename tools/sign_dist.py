"""分发签名：Ed25519 对索引做签名与验签（供应链，专家复盘 D5/S5）。

    python tools/sign_dist.py gen-key          # 生成密钥对（build/dist-keys/）
    python tools/sign_dist.py sign <index.json>   # 产出 <index.json>.sig
    python tools/sign_dist.py verify <index.json> # 验签
私钥只在生成机留存；公钥嵌入 tools/hj_manager.py（PUBLIC_KEY_HEX）。
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

ROOT = Path(__file__).resolve().parents[1]
KEYDIR = ROOT / "build" / "dist-keys"
PRIV = KEYDIR / "hanjie_ed25519.pem"
PUB = KEYDIR / "hanjie_ed25519.pub"


def _digest(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def gen_key():
    KEYDIR.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    PRIV.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ))
    PUB.write_text(key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ).hex(), encoding="utf-8")
    print("私钥:", PRIV, "（勿提交到公开仓库）")
    print("公钥:", PUB, "（嵌入 hj_manager.py 的 PUBLIC_KEY_HEX）")


def _load_priv() -> Ed25519PrivateKey:
    data = PRIV.read_bytes()
    if b"-----BEGIN" in data[:20]:
        return serialization.load_pem_private_key(data, password=None)
    return Ed25519PrivateKey.from_private_bytes(data)


def sign(index: Path):
    key = _load_priv()
    sig = key.sign(index.read_bytes())  # 直接签原始字节（Ed25519 内部会做 SHA-512）
    out = index.with_suffix(index.suffix + ".sig")
    out.write_text(sig.hex(), encoding="utf-8")
    print("已签名:", out)


def verify(index: Path, pub_hex: str | None = None) -> bool:
    sig_path = index.with_suffix(index.suffix + ".sig")
    if not sig_path.exists():
        print(f"缺签名文件: {sig_path}")
        return False
    try:
        pub = Ed25519PublicKey.from_public_bytes(
            bytes.fromhex(pub_hex or PUB.read_text(encoding="utf-8")))
        pub.verify(bytes.fromhex(sig_path.read_text(encoding="utf-8")),
                   index.read_bytes())
        return True
    except (InvalidSignature, ValueError) as exc:
        print(f"验签失败: {exc}")
        return False


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "gen-key":
        gen_key()
    elif cmd == "sign" and len(sys.argv) > 2:
        sign(Path(sys.argv[2]))
    elif cmd == "verify" and len(sys.argv) > 2:
        ok = verify(Path(sys.argv[2]))
        print("通过" if ok else "不通过")
        sys.exit(0 if ok else 1)
    else:
        print(__doc__)
