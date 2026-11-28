import re
import zipfile

p = r'E:\deepseek_r1\汉界\build\softreg\03-源程序.docx'
x = zipfile.ZipFile(p).read('word/document.xml').decode('utf-8')
print('br 元素总数', len(re.findall(r'<w:br[ /]', x)))
print('显式分页符', x.count('w:type="page"'))
print('段落数', x.count('<w:p '))
