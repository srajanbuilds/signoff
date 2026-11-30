import hashlib
import json
import os
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from adaption import Adaption

client = Adaption()
with open("batch_ids.json", "r", encoding="utf-8") as f:
    batches = json.load(f)

# 1. Check status of all 3 batches
pending = []
for key, info in batches.items():
    res = client.datasets.get_status(info["id"])
    print(f"{key:20s} | Status: {res.status}")
    if res.status not in ("ready", "succeeded", "completed"):
        pending.append((key, res.status))

if pending:
    print("\nSome batches are still running. Re-run this script once all 3 succeed.")
    raise SystemExit(0)

# 2. Download any batch not already on disk
raw_rows = []
for key, info in batches.items():
    out_file = f"{key}.jsonl"
    if not os.path.exists(out_file):
        print(f"Downloading {out_file}...")
        client.datasets.download(info["id"], file_format="jsonl").write_to_file(out_file)
    with open(out_file, "r", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            row["_batch"] = key
            raw_rows.append(row)

print(f"\nTotal raw rows downloaded: {len(raw_rows)}")

# 3. Deduplicate on normalized prompt
seen = set()
deduped = []
for row in raw_rows:
    norm = re.sub(r"\s+", " ", row.get("enhanced_prompt", "")).strip()
    h = hashlib.sha256(norm.encode("utf-8")).hexdigest()
    if h not in seen:
        seen.add(h)
        deduped.append(row)

print(f"After deduplication:       {len(deduped)} (removed {len(raw_rows) - len(deduped)} duplicates)")

# 4. Parallel iverilog -Wall -g2001 verification
def verify_row(row):
    comp = row.get("enhanced_completion", "")
    has_sections = "### Diagnosis" in comp and "### Fixed RTL" in comp
    match = re.search(r"```(?:verilog|systemverilog)?\s*(.*?)```", comp, re.DOTALL | re.IGNORECASE)
    if not (has_sections and match):
        return (row, "format_fail", "Missing sections or code block")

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
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout).strip().splitlines()[0]
            return (row, "compile_fail", msg)
        if proc.stderr.strip():
            msg = proc.stderr.strip().splitlines()[0]
            return (row, "warning", msg)
        return (row, "clean", "")

print("Running parallel iverilog -Wall -g2001 verification...")
counts = {"clean": 0, "warning": 0, "compile_fail": 0, "format_fail": 0}
per_batch = {k: {"total": 0, "clean": 0} for k in batches}
clean_rows = []

with ThreadPoolExecutor(max_workers=8) as ex:
    futures = [ex.submit(verify_row, r) for r in deduped]
    for i, fut in enumerate(as_completed(futures), start=1):
        row, status, _ = fut.result()
        counts[status] += 1
        bkey = row.pop("_batch")
        per_batch[bkey]["total"] += 1
        if status == "clean":
            per_batch[bkey]["clean"] += 1
            clean_rows.append(row)
        if i % 1000 == 0 or i == len(deduped):
            print(f"  Checked {i}/{len(deduped)} | Clean so far: {counts['clean']}")

# 5. Save clean JSONL + curation report for model card
with open("verilog_train_clean.jsonl", "w", encoding="utf-8") as fout:
    for r in clean_rows:
        fout.write(json.dumps(r) + "\n")

report = {
    "raw_rows": len(raw_rows),
    "deduplicated_rows": len(deduped),
    "duplicates_removed": len(raw_rows) - len(deduped),
    "counts": counts,
    "zero_warning_rate_pct": round(counts["clean"] / len(deduped) * 100, 2),
    "per_batch": per_batch,
}
with open("curation_report.json", "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2)

print("\n--- Curation Summary ---")
print(json.dumps(report, indent=2))
print("Saved final training set to verilog_train_clean.jsonl")