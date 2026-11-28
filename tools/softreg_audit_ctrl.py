"""探针：字符串含控制字符时生成的 C/Python 是否合法。"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'E:\deepseek_r1\汉界')
PY = sys.executable
W = ROOT / 'build' / 'audit'


def hj(*a):
    p = subprocess.run([PY, str(ROOT / 'tools' / 'hj.py'), *map(str, a)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, p.stdout.strip(), p.stderr.strip()


# 字符串里塞一个裸控制字符 0x01（不经转义，直接写字节）
src = '定义 主():\n    印("A\x01B")\n'
(W / 'ctrl.hj').write_bytes(src.encode('utf-8'))
rc, out, err = hj('run', W / 'ctrl.hj')
print('run rc=', rc, 'out=', repr(out[:40]), 'err=', err[:80])

for tgt in ('py', 'c'):
    rc, out, err = hj('to', W / 'ctrl.hj', '--to', tgt)
    line = [l for l in out.splitlines() if 'A' in l and 'B' in l]
    print(f'{tgt} rc={rc}', line[:1], err[:60])
