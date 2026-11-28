# 随附字体

V1.0 起，汉界只使用本目录里的字体（漏洞审查 A8）。

## 已随附

| 文件 | 字体 | 授权 | 覆盖 |
|---|---|---|---|
| `NotoSerifCJKsc-Regular.otf` | Noto Serif CJK SC（思源宋体同源） | SIL Open Font License 1.1（见 `LICENSE-NotoSerifCJK.txt`） | 8105/8105 规范汉字全覆盖 |

来源：https://github.com/notofonts/noto-cjk （Serif/OTF/SimplifiedChinese）

## 规则

- `--font` 与 `HJ_FONT` **只能指向本目录内的文件**；指向目录外会被拒绝。
- 目录为空时，`hj glyph` 的导出功能会直接报错，而不是回落到系统字体。
- 换字体只要把新的 `.ttf/.ttc/.otf` 放进来；建议同样用 OFL 授权字体。
