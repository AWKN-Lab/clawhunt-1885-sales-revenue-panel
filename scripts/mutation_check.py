#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""变异自证：证明测试真能抓住回归，不是恒绿。

A 相：原样跑 pytest 全过。
B 相：依次注入 3 个变异（每次只改一处，跑完立即恢复并核对 SHA256）：
  M1 首年金额改取合同总额（不按年拆分），预期 test_first_year_three_year_contract 失败；
  M2 中位数改成均值，预期 test_median_odd_count 失败；
  M3 线索 -> 参观转化率分子分母互换，预期 test_lead_to_visit_rate_hand_computed 失败。
任一相不符合预期即 exit 1；全部符合打印 MUTATION CHECK: PASS。
用法：python3 scripts/mutation_check.py [pytest解释器]
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "src" / "sales_revenue.py"

MUTANTS = [
    (
        "M1-first-year-uses-total",
        "    return contract.total_cents // contract.years\n",
        "    return contract.total_cents  # MUTATED: no yearly split\n",
        ["tests/test_sales_revenue.py::test_first_year_three_year_contract"],
    ),
    (
        "M2-median-uses-mean",
        "    return (ordered[mid - 1] + ordered[mid]) // 2\n",
        "    return sum(ordered) // len(ordered)  # MUTATED: mean instead of median\n",
        ["tests/test_sales_revenue.py::test_median_even_count_mean_differs"],
    ),
    (
        "M3-rate-numerator-denominator-swapped",
        '    return numerator * 10000 // denominator\n',
        '    return denominator * 10000 // numerator  # MUTATED: rate inverted\n',
        ["tests/test_sales_revenue.py::test_lead_to_visit_rate_hand_computed"],
    ),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(py: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [py, "-m", "pytest", "-q", *args],
        cwd=ROOT, capture_output=True, text=True, timeout=600,
    )


def main() -> int:
    py = sys.argv[1] if len(sys.argv) > 1 else sys.executable
    original = TARGET.read_text(encoding="utf-8")
    sha_before = sha(TARGET)

    a = run(py, ["tests/"])
    last = a.stdout.strip().splitlines()[-1] if a.stdout.strip() else ""
    print("A-phase:", last)
    if a.returncode != 0:
        print("MUTATION CHECK: FAIL (A phase did not pass)")
        print(a.stdout[-2000:], a.stderr[-2000:])
        return 1

    caught = 0
    for name, anchor, mutated, tests in MUTANTS:
        assert anchor in original, f"mutation anchor not found: {name}"
        TARGET.write_text(original.replace(anchor, mutated, 1),
                          encoding="utf-8")
        try:
            b = run(py, tests)
        finally:
            TARGET.write_text(original, encoding="utf-8")
        ok = b.returncode != 0 and sha(TARGET) == sha_before
        print(f"{name}: returncode={b.returncode} restored_sha_ok={sha(TARGET) == sha_before}")
        if not ok:
            print(f"MUTATION CHECK: FAIL ({name} not caught or file not restored)")
            print(b.stdout[-2000:], b.stderr[-2000:])
            return 1
        caught += 1

    c = run(py, ["tests/"])
    last = c.stdout.strip().splitlines()[-1] if c.stdout.strip() else ""
    print("C-phase:", last)
    if c.returncode != 0 or sha(TARGET) != sha_before:
        print("MUTATION CHECK: FAIL (C phase did not pass or file changed)")
        return 1

    print(f"MUTATION CHECK: PASS (mutants caught {caught}/3)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
