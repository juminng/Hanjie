import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'E:\deepseek_r1\汉界')
PY = sys.executable

files = []
for base in ('src', 'tools'):
    for p in sorted((ROOT / base).rglob('*.py')):
        files.append(p)
total = 0
rows = []
for p in files:
    n = len(p.read_text(encoding='utf-8', errors='replace').splitlines())
    total += n
    rows.append((str(p.relative_to(ROOT)).replace('\\', '/'), n))
rows.sort(key=lambda x: -x[1])
print('源文件数', len(rows), '总行', total)
for r in rows[:20]:
    print(f'  {r[1]:>5}  {r[0]}')

print('\n--- CLI 子命令 ---')
hj = (ROOT / 'tools' / 'hj.py').read_text(encoding='utf-8')
import re
for m in re.finditer(r'add_parser\(\s*["\']([^"\']+)["\']', hj):
    print(' ', m.group(1))

print('\n--- 顶层常量/版本 ---')
for pat in ('VERSION', '版本'):
    for m in re.finditer(rf'{pat}\s*=\s*["\']([^"\']+)', hj):
        print(' ', pat, m.group(1))

readme = (ROOT / 'README.md').read_text(encoding='utf-8')
print('\n--- README 前 600 字 ---')
print(readme[:600])
print('\n--- 测试文件数 ---', len(list((ROOT / 'tests').glob('test_*.py'))))
print('--- 用例数 ---', len(list((ROOT / 'tests' / 'cases').glob('*.hj'))) if (ROOT/'tests'/'cases').exists() else 0)
