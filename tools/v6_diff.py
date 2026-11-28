"""比对：用户新改的 v4 vs. 我建 v5 时读取的 v4 基线。

基线不另存：v5 = 基线 + 已知 11 处改动，反向还原即得基线。
输出：改了哪些格、增删了哪些行。
"""
import difflib
import json

import openpyxl

BASE = r'E:\deepseek_r1\汉界\build\reports'
V4 = BASE + r'\Python汉化词法总表-v4.xlsx'
V5 = BASE + r'\Python汉化词法总表-v5.xlsx'

FIXES = [(111, '哨兵', '未实现哨兵'), (112, '布尔值', '调试标志'), (133, '父类', '父类代理'),
         (139, '字符串', '转义表示'), (176, '模块', '动态导入'), (178, '对象', '断点'),
         (182, '迭代器', '异步迭代器'), (183, '迭代器', '异步下一项'),
         (239, '编码错误', '编码解码错误'), (255, '异常组', '基异常组')]
NOTE_ROW = 428
NOTE_ADD = '；与行 373 重复（__rdivmod__），建议删除本行'

v5 = openpyxl.load_workbook(V5)
t5 = v5['总表']
base = [[t5.cell(r, c).value for c in range(1, 17)] for r in range(1, t5.max_row + 1)]
for row, old, new in FIXES:
    assert base[row - 1][3] == new, (row, base[row - 1][3])
    base[row - 1][3] = old
cur_note = base[NOTE_ROW - 1][14] or ''
assert NOTE_ADD in cur_note
base[NOTE_ROW - 1][14] = cur_note.replace(NOTE_ADD, '') or None

v4 = openpyxl.load_workbook(V4)
t4 = v4['总表']
user = [[t4.cell(r, c).value for c in range(1, 17)] for r in range(1, t4.max_row + 1)]

names_base = [r[2] for r in base[1:]]
names_user = [r[2] for r in user[1:]]
print('基线行', len(base), '现 v4 行', len(user))

sm = difflib.SequenceMatcher(None, names_base, names_user, autojunk=False)
inserted, deleted = [], []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'insert':
        inserted += list(range(j1, j2))
        print('插入行（现 v4 第 %d 行起 %d 行）' % (j1 + 2, j2 - j1))
        for j in range(j1, j2):
            print('   +', user[j + 1][:6])
    elif tag == 'delete':
        deleted += list(range(i1, i2))
        print('删除行（基线第 %d 行起 %d 行）' % (i1 + 2, i2 - i1))
    elif tag == 'replace':
        print('替换块 基线[%d:%d] 现[%d:%d]' % (i1 + 2, i2 + 2, j1 + 2, j2 + 2))
    elif tag == 'equal':
        pass

print('\n=== 逐格对比（按名称对齐后的公共行）===')
block = {}
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        for k in range(i2 - i1):
            block[i1 + k] = j1 + k

hdrs = ['母集', '子分类', '名称', '中文翻译', '种类', '说明', '关联', '命令词', '提示词',
        '限定词', '状态', '严重度', '红字评审', '建议', '备注问题', '来源']
changes = []
for i, j in sorted(block.items()):
    a, b = base[i + 1], user[j + 1]
    for c in range(16):
        if a[c] != b[c]:
            changes.append((j + 2, hdrs[c], a[c], b[c]))
print('改动格数', len(changes))
for r, col, a, b in changes:
    name = user[r - 1][2]
    print(f'  行{r} {col} [{name}]: {a!r} -> {b!r}')

print('\n=== 其它页 ===')
for name in ('语法示例', '修订对照', '待定', '标准库API'):
    x5, x4 = v5[name], v4[name]
    diffs = []
    ncol = min(4, x4.max_column) if name == '标准库API' else x4.max_column
    for r in range(1, max(x5.max_row, x4.max_row) + 1):
        for c in range(1, ncol + 1):
            if x5.cell(r, c).value != x4.cell(r, c).value:
                diffs.append((r, c, x5.cell(r, c).value, x4.cell(r, c).value))
    print(f'{name}: v5 {x5.max_row}x{x5.max_column} / v4 {x4.max_row}x{x4.max_column} 差异 {len(diffs)}')
    for d in diffs[:10]:
        print('   ', d)

print('\n=== 说明页 ===')
s5, s4 = v5['说明'], v4['说明']
for r in range(1, max(s5.max_row, s4.max_row) + 1):
    a = (s5.cell(r, 1).value, s5.cell(r, 2).value)
    b = (s4.cell(r, 1).value, s4.cell(r, 2).value)
    if a != b:
        print(f'  行{r}: v5={a} | v4={b}')
