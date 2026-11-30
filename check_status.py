import json
import time
from adaption import Adaption

client = Adaption()
DATASET_ID = "f113d483-9f68-4037-a28b-746cce06bc02"

while True:
    res = client.datasets.get_status(DATASET_ID)
    progress = getattr(res, "progress", None)
    if progress:
        pct = getattr(progress, "percent", None)
        done = getattr(progress, "processed_rows", None)
        total = getattr(progress, "total_rows", None)
        print(f"Status: {res.status} | Rows: {done}/{total} ({pct}%)")
    else:
        print(f"Status: {res.status} | Details: {res}")

    if res.status in ("ready", "succeeded", "completed"):
        break
    if res.status in ("failed", "error", "cancelled"):
        print("Error details:", getattr(res, "error_data", res))
        raise SystemExit(1)

    time.sleep(10)

client.datasets.download(
    DATASET_ID,
    file_format="jsonl",
).write_to_file("verilog_pilot_100.jsonl")

print("\nSaved to verilog_pilot_100.jsonl!")
with open("verilog_pilot_100.jsonl", "r", encoding="utf-8") as f:
    print(json.dumps(json.loads(f.readline()), indent=2))