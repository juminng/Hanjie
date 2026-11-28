"""C++ → 汉界 的转译可行性探针：拿真实 C++ 片段喂给现有 C 子集解析器。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hj.parser_c import parse_c  # noqa: E402
from hj.errors import HJError  # noqa: E402

SNIPPETS = {
    "结构体 + 指针": """
struct Point { int x; int y; };
int sum(struct Point *p) { return p->x + p->y; }
int main(void) { struct Point p; p.x = 1; p.y = 2; return sum(&p); }
""",
    "类 + 构造/析构 + 虚函数": """
class Shape {
public:
    Shape(int s) : size(s) {}
    virtual ~Shape() {}
    virtual int area() const { return 0; }
private:
    int size;
};
""",
    "模板函数": """
template <typename T>
T max_of(T a, T b) { return a > b ? a : b; }
""",
    "lambda": """
int main() {
    int base = 10;
    auto add = [base](int x) { return base + x; };
    return add(5);
}
""",
    "std::vector + 范围 for": """
#include <vector>
int total(const std::vector<int>& v) {
    int s = 0;
    for (int x : v) s += x;
    return s;
}
""",
    "命名空间 + using + 引用": """
namespace math { int twice(int& x) { x *= 2; return x; } }
using math::twice;
int main() { int v = 3; twice(v); return v; }
""",
    "纯 C 子集（对照）": """
/* hj-map
main 主
add 加
*/
#include <stdint.h>
int32_t add(int32_t a, int32_t b) { return a + b; }
int main(void) { int32_t r = add(1, 2); return r; }
""",
    "C 结构体（带映射块）": """
/* hj-map
main 主
Point 点
*/
#include <stdint.h>
struct Point { int32_t x; int32_t y; };
int main(void) { struct Point p; p.x = 1; return p.x; }
""",
}


def main():
    ok = fail = 0
    for name, src in SNIPPETS.items():
        try:
            prog = parse_c(src)
            ok += 1
            print(f"[通过] {name}")
        except HJError as exc:
            fail += 1
            print(f"[失败] {name}\n        {str(exc)[:120]}")
        except Exception as exc:  # noqa: BLE001
            fail += 1
            print(f"[异常] {name}\n        {type(exc).__name__}: {exc}"[:160])
    print(f"\n通过 {ok} / 失败 {fail}")


if __name__ == "__main__":
    main()
