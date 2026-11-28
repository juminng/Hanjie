"""漏洞审查探针 v2：用真实语法，检查转义、BOM、字节码校验、递归与循环。"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'E:\deepseek_r1\汉界')
PY = sys.executable
W = ROOT / 'build' / 'audit'
W.mkdir(parents=True, exist_ok=True)


def hj(*args, timeout=30):
    try:
        p = subprocess.run([PY, str(ROOT / 'tools' / 'hj.py'), *map(str, args)],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 'TIMEOUT', '', f'超过 {timeout}s 未结束'


def show(title, rc, out, err):
    print(f'--- {title} [rc={rc}]')
    for label, v in (('OUT', out), ('ERR', err)):
        if v:
            print(f'  {label}:', v.strip()[:300].replace('\n', '\n       '))


# 1 转义：引号 / 反斜杠 / 换行 / 百分号 / 花括号
src = '定义 主():\n    印("引号\\" 反斜杠\\\\ 换行\\n 百分号% 花括号{}")\n'
(W / 'esc.hj').write_text(src, encoding='utf-8')
for tgt in ('py', 'c'):
    rc, out, err = hj('to', W / 'esc.hj', '--to', tgt)
    show(f'转义 → {tgt}', rc, out, err)
rc, out, err = hj('run', W / 'esc.hj')
show('转义 → 运行', rc, out, err)

# 2 BOM
(W / 'bom.hj').write_bytes('\ufeff定义 主():\n    印(1)\n'.encode('utf-8'))
rc, out, err = hj('run', W / 'bom.hj')
show('UTF-8 BOM', rc, out, err)

# 3 字节码结构
(W / 'ok.hj').write_text('定义 主():\n    印(1)\n', encoding='utf-8')
rc, out, err = hj('build', W / 'ok.hj', '-o', W / 'ok')
show('正常编译', rc, out, err)
data = (W / 'ok.bin').read_bytes()
print('  .bin 长度', len(data), '前 32 字节', data[:32].hex(' '))

# 4 改指令字为保留操作码 0x7F（假定头部之后是指令区）
if len(data) > 24:
    d = bytearray(data)
    d[-8:] = bytes([0x7F, 0, 0, 0]) + d[-4:]
    (W / 'reserved.bin').write_bytes(bytes(d))
    rc, out, err = hj('disasm', W / 'reserved.bin')
    show('保留操作码 0x7F（尾部改写）', rc, out, err)

# 5 截断字节码
(W / 'trunc.bin').write_bytes(data[:len(data) // 2])
rc, out, err = hj('run', W / 'trunc.bin')
show('字节码被截断一半', rc, out, err)

# 6 无限递归
rec = '定义 递归(甲):\n    返 递归(甲)\n\n定义 主():\n    印(递归(1))\n'
(W / 'rec.hj').write_text(rec, encoding='utf-8')
rc, out, err = hj('run', W / 'rec.hj', timeout=30)
show('无限递归', rc, out, err)

# 7 无限循环：限制 5 秒
loop = '定义 主():\n    甲 = 1\n    当 甲 大 0:\n        甲 = 甲 + 1\n'
(W / 'loop.hj').write_text(loop, encoding='utf-8')
rc, out, err = hj('run', W / 'loop.hj', timeout=5)
show('无限循环（5 秒超时）', rc, out, err)

# 8 整数溢出 / 除零
for name, body in (('div0', '    印(1 / 0)\n'), ('overflow', '    印(2147483647 + 1)\n')):
    (W / f'{name}.hj').write_text(f'定义 主():\n{body}', encoding='utf-8')
    rc, out, err = hj('run', W / f'{name}.hj')
    show(name, rc, out, err)
