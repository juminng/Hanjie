"""JIT 立项探针（v1.70）：模板 JIT 的可行性原型。

思路：把 HVM 字节码逐条翻译成 C（每个指令一个基本块 + goto 跳转），
交给本机 TCC 编成本机可执行文件，跑出与解释器一致的结果。
这一条路把「JIT」实现成「AOT 到本机 + 进程内编译」，落地成本最低。

用法：python tools/jit_probe.py  （打印加速比与正确性）
"""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hj import api  # noqa: E402
from hj.toolchain import find_cc  # noqa: E402
from hj.vm import VM  # noqa: E402

MEM = 65536

# 不支持的指令（探针范围外，遇到就明确报错而不是静默出错）
UNSUPPORTED = {
    "载浮", "加浮", "减浮", "乘浮", "除浮", "比浮", "化整", "化浮",
    "加长", "减长", "乘长", "比长", "读", "写", "印址", "载半", "存半",
    "除", "余",
}

CMP_INV = {"==": "!=", "!=": "==", ">": "<=", "<": ">=", ">=": "<", "<=": ">"}
JUMP = {"等": "z", "不等": "!z", "大": "g", "小": "l", "大等": "g||z", "小等": "l||z"}


def s32(expr: str) -> str:
    return f"((int32_t)({expr}))"


def compile_asm(asm) -> str:
    """把 Assembly 翻译成 C 源码。"""
    pool = asm.pool
    insns = asm.insns
    out = [
        "#include <stdint.h>",
        "#include <stdio.h>",
        "#include <stdlib.h>",
        f"static uint8_t mem[{MEM}];",
        "static uint32_t r[32];",
        "static uint32_t stk[65536];",
        "static uint32_t sp = 0;",
        "static int z, l, g;",
        "static uint32_t heap = %d;" % MEM,
        "static uint32_t ld(uint32_t a){ return (uint32_t)mem[a] | ((uint32_t)mem[a+1]<<8) | "
        "((uint32_t)mem[a+2]<<16) | ((uint32_t)mem[a+3]<<24); }",
        "static void st(uint32_t a, uint32_t v){ mem[a]=v; mem[a+1]=v>>8; mem[a+2]=v>>16; mem[a+3]=v>>24; }",
        "static uint32_t rd8(uint32_t a){ return mem[a]; }",
        "static void wr8(uint32_t a, uint32_t v){ mem[a]=v; }",
        "int main(void){",
        "    static void *L[%d];" % (max((i.addr for i in insns), default=0) + 1),
    ]
    for ins in insns:
        out.append(f"    L[{ins.addr}] = &&A{ins.addr};")
    entry = getattr(asm, "entry", 0) or 0
    out.append(f"    goto *L[{entry}];")
    for ins in insns:
        out.extend(_block(ins, pool))
    out.append("  END:")
    out.append("    return 0;")
    out.append("}")
    return "\n".join(out)


def _block(ins, pool: list[str]) -> list[str]:
    m = ins.mnem
    L = f"  A{ins.addr}:"
    if m in UNSUPPORTED:
        raise SystemExit(f"探针不支持指令：{m}（{ins.addr}）")
    body = []
    if m == "空":
        body = [";"]
    elif m == "停":
        body = ["goto END;"]
    elif m == "压":
        body = [f"stk[sp++] = r[{ins.rs1}];"]
    elif m == "弹":
        body = [f"r[{ins.rd}] = stk[--sp];"]
    elif m == "压址":
        body = [f"stk[sp++] = {ins.imm}u;"]
    elif m == "返":
        body = ["{ uint32_t t = stk[--sp]; goto *L[t]; }"]
    elif m == "跳寄":
        body = [f"goto *L[r[{ins.rs1}]];"]
    elif m == "载":
        body = [f"r[{ins.rd}] = {ins.imm}u;"]
    elif m == "移":
        body = [f"r[{ins.rd}] = r[{ins.rs1}];"]
    elif m in ("加", "减", "乘", "位与", "位或", "位异"):
        op = {"加": "+", "减": "-", "乘": "*", "位与": "&", "位或": "|", "位异": "^"}[m]
        body = [f"r[{ins.rd}] = r[{ins.rs1}] {op} r[{ins.rs2}];"]
    elif m == "位反":
        body = [f"r[{ins.rd}] = ~r[{ins.rs1}];"]
    elif m == "左移":
        body = [f"r[{ins.rd}] = r[{ins.rs1}] << (r[{ins.rs2}] & 31);"]
    elif m == "右移":
        body = [f"r[{ins.rd}] = (uint32_t)({s32(f'r[{ins.rs1}]')} >> (r[{ins.rs2}] & 31));"]
    elif m in ("加即", "减即", "乘即"):
        op = {"加即": "+", "减即": "-", "乘即": "*"}[m]
        body = [f"r[{ins.rd}] = r[{ins.rs1}] {op} (uint32_t)({ins.imm});"]
    elif m == "存":
        body = [f"st(r[{ins.rs1}] + {ins.imm}u, r[{ins.rd}]);"]
    elif m == "取":
        body = [f"r[{ins.rd}] = ld(r[{ins.rs1}] + {ins.imm}u);"]
    elif m == "载字":
        body = [f"r[{ins.rd}] = rd8(r[{ins.rs1}] + {ins.imm}u);"]
    elif m == "分配":
        body = [
            f"if (heap < r[{ins.rs1}]) {{ fprintf(stderr, \"heap exhausted\\n\"); return 1; }}",
            f"heap -= r[{ins.rs1}];",
            "if (heap < r[30]) { fprintf(stderr, \"heap/stack collision\\n\"); return 2; }",
            f"r[{ins.rd}] = heap;",
        ]
    elif m == "释放":
        body = [";"]  # v1 软校验，无副作用
    elif m == "存字":
        body = [f"wr8(r[{ins.rs1}] + {ins.imm}u, r[{ins.rd}]);"]
    elif m == "比":
        body = [
            f"{{ int32_t a = {s32(f'r[{ins.rs1}]')}, b = {s32(f'r[{ins.rs2}]')};",
            "  z = (a == b); l = (a < b); g = (a > b); }",
        ]
    elif m in JUMP:
        body = [f"if ({JUMP[m]}) goto *L[{ins.imm}];"]
    elif m == "跳":
        body = [f"goto *L[{ins.imm}];"]
    elif m == "印":
        body = [f'printf("%d\\n", {s32(f"r[{ins.rs1}]")});']
    elif m == "印串":
        text = pool[ins.imm] if 0 <= ins.imm < len(pool) else ""
        esc = text.replace("\\", "\\\\").replace('"', '\\"')
        body = [f'printf("{esc}\\n");']
    elif m == "印符":
        body = [f"putchar((int)r[{ins.rs1}]);"]
    else:
        raise SystemExit(f"探针不支持指令：{m}（{ins.addr}）")
    return [L] + ["    " + b for b in body]


def jit_run(asm) -> tuple[str, float]:
    """模板 JIT：翻译 C → TCC 编译 → 执行，返回 (输出, 秒)。"""
    cc = find_cc()
    if cc is None:
        raise SystemExit("找不到 C 编译器")
    c_src = compile_asm(asm)
    with tempfile.TemporaryDirectory() as td:
        c_path = Path(td) / "jit.c"
        exe = Path(td) / "jit.exe"
        c_path.write_text(c_src, encoding="utf-8")
        r = subprocess.run([str(cc), str(c_path), "-o", str(exe)], capture_output=True)
        if r.returncode != 0:
            raise SystemExit("TCC 编译失败：" + r.stderr.decode("utf-8", "replace")[:400])
        t0 = time.perf_counter()
        out = subprocess.run([str(exe)], capture_output=True)
        dt = time.perf_counter() - t0
        return out.stdout.decode("utf-8", "replace"), dt


PROGRAMS = {
    "循环求和(100 万次)": """定义 主():
    和 = 0
    序 = 0
    当 序 < 1000000:
        和 = 和 + 序
        序 = 序 + 1
    印(和)
""",
    "斐波那契(递归 20)": """定义 斐(甲):
    若 甲 < 2:
        返 甲
    返 斐(甲 - 1) + 斐(甲 - 2)

定义 主():
    印(斐(20))
""",
    "数组读写(1000 次)": """定义 主():
    数组 甲, 1000
    序 = 0
    当 序 < 1000:
        甲[序] = 序 * 2
        序 = 序 + 1
    和 = 0
    序 = 0
    当 序 < 1000:
        和 = 和 + 甲[序]
        序 = 序 + 1
    印(和)
""",
}


def bench_vm(image) -> tuple[str, float]:
    t0 = time.perf_counter()
    out = api.run_assembly(image, step_limit=200_000_000)
    return out, time.perf_counter() - t0


def main():
    print(f"Python {sys.version.split()[0]}；探针范围：算术/内存/比较/跳转/印（无调用/浮点/字符串尾）")
    total_vm = total_jit = 0.0
    for name, src in PROGRAMS.items():
        image, _ = api.compile_text(src)
        # HVM 的 insns 需要从 VM 拿
        vm = VM(image)
        vm.insns  # noqa: B018
        asm = _asm_with_insns(image)
        vm_out, vm_dt = bench_vm(image)
        try:
            jit_out, jit_dt = jit_run(asm)
        except SystemExit as exc:
            print(f"{name:<20} JIT 跳过：{exc}")
            continue
        norm = lambda s: s.replace("\r\n", "\n")
        ok = "一致" if norm(vm_out) == norm(jit_out) else f"不一致! vm={vm_out!r} jit={jit_out!r}"
        speed = vm_dt / jit_dt if jit_dt else float("inf")
        print(f"{name:<20} HVM {vm_dt:7.3f}s  JIT {jit_dt:7.4f}s  加速 {speed:6.1f}×  {ok}")
        total_vm += vm_dt
        total_jit += jit_dt
    if total_jit:
        print(f"{'合计':<20} HVM {total_vm:7.3f}s  JIT {total_jit:7.4f}s  加速 {total_vm / total_jit:6.1f}×")


class _Asm:
    def __init__(self, image, insns, entry=0):
        self.pool = image.pool
        self.insns = insns
        self.entry = entry


def _asm_with_insns(image):
    from hj import isa

    insns = []
    pc = 0
    while pc < len(image.words):
        ins = isa.decode(image.words, pc)
        insns.append(ins)
        pc += ins.size
    entry = 0
    if getattr(image, "labels", None) and getattr(image, "entry", None):
        entry = image.labels.get(image.entry, 0) or 0
    return _Asm(image, insns, entry)


if __name__ == "__main__":
    main()
