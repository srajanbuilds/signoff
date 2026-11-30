import json
import os
import re
import subprocess
import tempfile

INPUT_FILE = "verilog_pilot_100.jsonl"
CLEAN_FILE = "verilog_pilot_clean.jsonl"

total = 0
format_ok = 0
compile_ok = 0
zero_warn_ok = 0
errors = []

with open(INPUT_FILE, "r", encoding="utf-8") as fin, open(CLEAN_FILE, "w", encoding="utf-8") as fout:
    for idx, line in enumerate(fin, start=1):
        row = json.loads(line)
        total += 1

        comp = row.get("enhanced_completion", "")
        has_sections = "### Diagnosis" in comp and "### Fixed RTL" in comp
        match = re.search(r"```(?:verilog|systemverilog)?\s*(.*?)```", comp, re.DOTALL | re.IGNORECASE)

        if not (has_sections and match):
            errors.append((idx, "Format/code block missing"))
            continue

        format_ok += 1
        code = match.group(1).strip()

        with tempfile.TemporaryDirectory() as tmpdir:
            v_path = os.path.join(tmpdir, "design.v")
            out_path = os.path.join(tmpdir, "design.vvp")
            with open(v_path, "w", encoding="utf-8") as vf:
                vf.write(code + "\n")

            proc = subprocess.run(
                ["iverilog", "-Wall", "-g2001", "-o", out_path, v_path],
                capture_output=True,
                text=True,
            )

            if proc.returncode == 0:
                compile_ok += 1
                if not proc.stderr.strip():
                    zero_warn_ok += 1
                    fout.write(json.dumps(row) + "\n")
                else:
                    errors.append((idx, f"Warning: {proc.stderr.strip().splitlines()[0]}"))
            else:
                err_msg = (proc.stderr or proc.stdout).strip().splitlines()[0]
                errors.append((idx, f"Compile error: {err_msg}"))

print(f"Total rows:         {total}")
print(f"Format compliant:   {format_ok}/{total} ({format_ok/total*100:.1f}%)")
print(f"Compiled cleanly:   {compile_ok}/{total} ({compile_ok/total*100:.1f}%)")
print(f"Zero-warning clean: {zero_warn_ok}/{total} ({zero_warn_ok/total*100:.1f}%)")
print(f"Saved clean rows to: {CLEAN_FILE}")

if errors:
    print("\nSample issues (first 5):")
    for row_num, msg in errors[:5]:
        print(f"  Row {row_num}: {msg}")