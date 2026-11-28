import json
import glob
import collections

BASE = r'E:\deepseek_r1\汉界\build\reports\_v5'
api = json.load(open(BASE + r'\api_rows.json', encoding='utf-8'))
lex = json.load(open(BASE + r'\lex_rows.json', encoding='utf-8'))
keys = {f"{x['模块']}::{x['名称']}" for x in api}

got = {}
dup = []
for f in sorted(glob.glob(BASE + r'\out_api_*.json')):
    data = json.load(open(f, encoding='utf-8'))
    for it in data:
        k = it['key']
        if k in got:
            dup.append(k)
        got[k] = it
print('翻译条数', len(got), '重复', len(dup))
miss = keys - set(got)
extra = set(got) - keys
print('缺', len(miss), sorted(miss)[:10])
print('多', len(extra), sorted(extra)[:10])
print('常用度分布', collections.Counter(v['常用度'] for v in got.values()))
bad = [k for k, v in got.items() if v['常用度'] not in ('高频', '常用', '少用')]
print('非法常用度', bad[:5])
long = [(k, len(v['中文说明'])) for k, v in got.items() if len(v['中文说明']) > 45]
print('超长', len(long), long[:5])
ascii_left = [k for k, v in got.items() if len(v['中文说明']) < 4]
print('过短', ascii_left[:10])

rows_ok = set(range(2, 2 + len(lex)))
fnd = []
for f in sorted(glob.glob(BASE + r'\out_lex_*.json')):
    data = json.load(open(f, encoding='utf-8'))
    for it in data:
        it['_file'] = f.split('\\')[-1]
        fnd.append(it)
print('审计发现', len(fnd))
print('严重度', collections.Counter(x['严重度'] for x in fnd))
print('类型', collections.Counter(x['问题类型'] for x in fnd))
badrow = [x for x in fnd if x['行号'] not in rows_ok]
print('行号越界', len(badrow), [(x['行号'], x['_file']) for x in badrow][:10])
for x in fnd:
    if x['严重度'] == '高':
        print('高|', x['行号'], x['问题类型'], '|', x['问题'], '->', x['建议'])
