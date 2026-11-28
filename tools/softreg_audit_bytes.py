"""定点验证：字节码里的非法操作码是否被拒。"""
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'E:\deepseek_r1\汉界')
PY = sys.executable
W = ROOT / 'build' / 'audit'
HEADER = struct.Struct("<4sBBHI")


def hj(*args):
    p = subprocess.run([PY, str(ROOT / 'tools' / 'hj.py'), *map(str, args)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, p.stdout.strip(), p.stderr.strip()


W.joinpath('ok.hj').write_text('定义 主():\n    印(1)\n', encoding='utf-8')
print(hj('build', W / 'ok.hj', '-o', W / 'ok')[1])
data = (W / 'ok.bin').read_bytes()
magic, ver, flag, resv, count = HEADER.unpack_from(data, 0)
words = list(struct.unpack_from(f'<{count}I', data, HEADER.size))
print('头', magic, ver, flag, resv, count, '| words', [hex(w) for w in words])

for name, idx, val in (('reserved_op', 3, 0x7F000000),
                       ('no_wide_mnem', 3, 0x89000000),
                       ('jump_oob', 3, (0x17 << 24) | 999),
                       ('pool_oob', 3, (0x21 << 24) | 400)):
    w = list(words)
    w[idx] = val
    payload = HEADER.pack(magic, ver, flag, resv, count) + struct.pack(f'<{count}I', *w)
    p = W / f'{name}.bin'
    p.write_bytes(payload)
    for cmd in ('disasm', 'run'):
        rc, out, err = hj(cmd, p)
        print(f'{name}: {cmd} rc={rc} out={out[:60]!r} err={err[:90]!r}')
