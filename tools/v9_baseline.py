import json

D = r'E:\deepseek_r1\汉界\build\reports\_v9'
lex = json.load(open(D + r'\lex_all.json', encoding='utf-8'))
G = r'E:\deepseek_r1\汉界\data\glyphs\index_8105.jsonl'
ing = {json.loads(l)['char'] for l in open(G, encoding='utf-8')}

cmds = []
for d in lex:
    c = str(d['命令词'] or '').strip()
    if c:
        cmds.append(c)
chars = [ch for c in cmds for ch in c]
inside = [ch for ch in chars if ch in ing]
outside = [ch for ch in chars if ch not in ing]
# 13 位序号码：表内字 13 位；表外字走转义 8 位标记 + 16 位码位
bits = len(inside) * 13 + len(outside) * 24
print('命令词', len(cmds), '| 字符', len(chars), '| 表内', len(inside), '| 表外', len(outside))
print('13 位序号码 平均比特', round(bits / len(cmds), 2), '平均字节', round(bits / len(cmds) / 8, 2))
print('不同表内字', len(set(inside)))
