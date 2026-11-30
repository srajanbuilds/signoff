import json
import os
import re
import subprocess
import tempfile
from collections import defaultdict


def extract_verilog(text: str) -> str:
    if not text:
        return ""
    section = text.split("### Fixed RTL")[-1] if "### Fixed RTL" in text else text
    blocks = re.findall(r"```(?:verilog|systemverilog|v)?\s*\n(.*?)```", section, re.DOTALL | re.IGNORECASE)
    if blocks:
        return blocks[-1].strip()
    return ""


def grade_one(rtl_code: str, testbench: str, timeout: int = 10) -> dict:
    if not rtl_code:
        return {"compiled": False, "zero_warnings": False, "passed": False, "error": "no_verilog_block"}

    with tempfile.TemporaryDirectory() as tmp:
        dut_path = os.path.join(tmp, "dut.v")
        tb_path = os.path.join(tmp, "tb.v")
        out_path = os.path.join(tmp, "sim.vvp")

        with open(dut_path, "w", encoding="utf-8") as f:
            f.write(rtl_code)
        with open(tb_path, "w", encoding="utf-8") as f:
            f.write(testbench)

        try:
            comp = subprocess.run(
                ["iverilog", "-Wall", "-g2001", "-o", out_path, dut_path, tb_path],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {"compiled": False, "zero_warnings": False, "passed": False, "error": "compile_timeout"}

        if comp.returncode != 0:
            return {
                "compiled": False,
                "zero_warnings": False,
                "passed": False,
                "error": (comp.stderr or comp.stdout).strip()[:400],
            }

        zero_warnings = not bool((comp.stderr or "").strip())

        try:
            sim = subprocess.run(
                ["vvp", out_path],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {"compiled": True, "zero_warnings": zero_warnings, "passed": False, "error": "sim_timeout"}

        combined = f"{sim.stdout}\n{sim.stderr}".strip()
        upper = combined.upper()
        failed = (sim.returncode != 0) or ("FAIL" in upper) or ("ERROR" in upper) or ("MISMATCH" in upper)
        passed = not failed

        return {
            "compiled": True,
            "zero_warnings": zero_warnings,
            "passed": passed,
            "error": "" if passed else combined[:400],
        }


def evaluate_predictions(bench_path: str, preds_path: str, report_path: str) -> dict:
    with open(bench_path, "r", encoding="utf-8") as f:
        bench = [json.loads(line) for line in f if line.strip()]

    preds = {}
    with open(preds_path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                preds[row["id"]] = row.get("completion", "")

    results = []
    by_cat = defaultdict(lambda: {"total": 0, "passed": 0, "compiled": 0, "zero_warnings": 0})

    for item in bench:
        pid = item["id"]
        cat = item.get("category", "unknown")
        rtl = extract_verilog(preds.get(pid, ""))
        res = grade_one(rtl, item["testbench"])
        res.update({"id": pid, "category": cat, "bug_class": item.get("bug_class", "")})
        results.append(res)

        by_cat[cat]["total"] += 1
        by_cat[cat]["compiled"] += int(res["compiled"])
        by_cat[cat]["zero_warnings"] += int(res["zero_warnings"])
        by_cat[cat]["passed"] += int(res["passed"])

    total = len(results)
    passed = sum(r["passed"] for r in results)
    compiled = sum(r["compiled"] for r in results)
    zero_warn = sum(r["zero_warnings"] for r in results)

    summary = {
        "total": total,
        "compiled": compiled,
        "zero_warnings": zero_warn,
        "passed": passed,
        "pass_at_1": round(100.0 * passed / total, 2) if total else 0.0,
        "by_category": dict(by_cat),
        "details": results,
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(f"\n=== Signoff-Bench-60 Results ({preds_path}) ===")
    print(f"Overall Pass@1 : {passed}/{total} ({summary['pass_at_1']}%)")
    print(f"Compiled       : {compiled}/{total} | Zero Warnings: {zero_warn}/{total}")
    for cat, s in by_cat.items():
        pct = round(100.0 * s["passed"] / s["total"], 1) if s["total"] else 0.0
        print(f"  - {cat:<15}: {s['passed']}/{s['total']} ({pct}%)")
    print(f"Saved report to {report_path}\n")
    return summary