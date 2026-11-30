import json
import re
import time
from adaption import Adaption

LEAK_PATTERNS = [
    r"actually correct",
    r"let'?s introduce a bug",
    r"satisfy the prompt",
    r"buggy[\"']?\s+fix context",
    r"as an ai",
    r"for the sake of this (?:prompt|exercise)",
]
leak_re = re.compile("|".join(LEAK_PATTERNS), re.IGNORECASE)

def strip_verilog_comments_and_ws(code):
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    code = re.sub(r"//.*", "", code)
    return re.sub(r"\s+", "", code)

kept = []
dropped_leak = 0
dropped_noop = 0

with open("verilog_train_clean.jsonl", "r", encoding="utf-8") as f:
    for line in f:
        row = json.loads(line)
        p = row.get("enhanced_prompt", "")
        c = row.get("enhanced_completion", "")

        if leak_re.search(p) or leak_re.search(c):
            dropped_leak += 1
            continue

        pm = re.search(r"```(?:verilog|systemverilog)?\s*(.*?)```", p, re.S | re.I)
        cm = re.search(r"```(?:verilog|systemverilog)?\s*(.*?)```", c, re.S | re.I)
        if pm and cm:
            if strip_verilog_comments_and_ws(pm.group(1)) == strip_verilog_comments_and_ws(cm.group(1)):
                dropped_noop += 1
                continue

        kept.append(row)

out_file = "verilog_train_final.jsonl"
with open(out_file, "w", encoding="utf-8") as fout:
    for r in kept:
        fout.write(json.dumps(r) + "\n")

with open("curation_report.json", "r", encoding="utf-8") as f:
    report = json.load(f)

report["post_audit"] = {
    "meta_leakage_removed": dropped_leak,
    "noop_fixes_removed": dropped_noop,
    "final_clean_rows": len(kept),
}
with open("curation_report.json", "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2)

print(f"Removed {dropped_leak} meta-leakage + {dropped_noop} no-op rows.")
print(f"Saved {len(kept)} spotless rows to {out_file}.")

client = Adaption()
print(f"\nUploading {out_file} to Adaption (raw mode)...")
dataset = client.datasets.upload_file(
    out_file,
    processing_mode="raw",
    column_mapping={
        "prompt": "enhanced_prompt",
        "completion": "enhanced_completion",
    },
)
dataset_id = dataset.dataset_id
print(f"Uploaded! Final Dataset ID: {dataset_id}")

while True:
    status = client.datasets.get_status(dataset_id)
    print(f"Status: {status.status} | Rows: {status.row_count}")
    if status.status == "failed":
        raise RuntimeError(f"Import failed: {status.error_data}")
    if status.row_count is not None and status.status not in ("running", "pending", "processing"):
        break
    time.sleep(5)

with open("clean_dataset_id.json", "w", encoding="utf-8") as f:
    json.dump({"dataset_id": dataset_id, "row_count": status.row_count}, f, indent=2)

print("\nDone! Updated clean_dataset_id.json and curation_report.json.")