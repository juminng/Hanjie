"""纯 Python Ed25519 验签（RFC 8032 参考实现，仅 verify，无任何外部依赖）。

用途：hj_manager.py 在用户机器上验分发索引签名，不依赖 cryptography。
自证：本文件末尾 selftest 用 RFC 8032 测试向量 1–3 自检。
"""
from __future__ import annotations

q = 2 ** 255 - 19
l = 2 ** 252 + 27742317777372353535851937790883648493
d = -121665 * pow(121666, q - 2, q) % q
I = pow(2, (q - 1) // 4, q)


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * pow(d * y * y + 1, q - 2, q)
    x = pow(xx, (q + 3) // 8, q)
    if (x * x - xx) % q:
        x = (x * I) % q
    if x % 2:
        x = q - x
    return x


By = 4 * pow(5, q - 2, q) % q  # y = 4/5 mod q
Bx = _xrecover(By)
B = (Bx % q, By % q, 1, (Bx * By) % q)


def _unpack(s: bytes) -> tuple[int, int, int, int]:
    if len(s) != 32:
        raise ValueError("点必须是 32 字节")
    raw = int.from_bytes(s, "little")
    y = raw & ((1 << 255) - 1)   # 先清掉最高位（x 的符号位），再做解压缩
    x = _xrecover(y)
    if bool(x & 1) != bool(raw & (1 << 255)):
        x = q - x
    return x % q, y, 1, (x * y) % q


def _edwards(P, Q):
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q
    a = (y1 - x1) * (y2 - x2) % q
    b = (y1 + x1) * (y2 + x2) % q
    c = t1 * 2 * d * t2 % q
    dd = z1 * 2 * z2 % q
    e = b - a
    f = dd - c
    g = dd + c
    h = b + a
    return (e * f) % q, (g * h) % q, (f * g) % q, (e * h) % q


def _scalarmult(P, e: int):
    if e == 0:
        return (0, 1, 1, 0)
    Q = _scalarmult(P, e // 2)
    Q = _edwards(Q, Q)
    if e & 1:
        Q = _edwards(Q, P)
    return Q


def _isoncurve(P) -> bool:
    x, y, z, t = P
    return (
        z % q
        and (x * y - z * t) % q == 0
        and (y * y - x * x - z * z - d * t * t) % q == 0
    )


def _encodepoint(P) -> bytes:
    x, y, z, _ = P
    zi = pow(z, q - 2, q)
    x = (x * zi) % q
    y = (y * zi) % q
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _modL(v: int) -> int:
    return v % l


def verify(sig: bytes, msg: bytes, pub: bytes) -> bool:
    """RFC 8032 verify。参数均为原始字节：sig 64、pub 32。"""
    if len(sig) != 64 or len(pub) != 32:
        raise ValueError(f"长度错误：sig {len(sig)}、pub {len(pub)}")
    import hashlib
    R = _unpack(sig[:32])
    A = _unpack(pub)
    S = int.from_bytes(sig[32:], "little")
    if S >= l:
        return False
    if not (_isoncurve(R) and _isoncurve(A)):
        return False
    h = int.from_bytes(hashlib.sha512(sig[:32] + pub + msg).digest(), "little")
    h = _modL(h)
    lhs = _scalarmult(B, S)
    rhs = _edwards(R, _scalarmult(A, h))
    return _encodepoint(lhs) == _encodepoint(rhs)


def _selftest() -> bool:
    import hashlib
    # RFC 8032 §7.1 测试向量 1–3
    vectors = [
        ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
         "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
         "", "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
             "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
        ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
         "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
         "72", "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
              "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
        ("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
         "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025",
         "af82", "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac"
                "18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),
    ]
    ok = True
    for sk, pk, msg, sig in vectors:
        m = bytes.fromhex(msg)
        r = verify(bytes.fromhex(sig), m, bytes.fromhex(pk))
        if not r:
            ok = False
        # 篡改必须失败
        if verify(bytes.fromhex(sig)[:32] + b"\x00" * 32, m, bytes.fromhex(pk)):
            ok = False
    return ok


if __name__ == "__main__":
    print("selftest:", "通过" if _selftest() else "失败")
