import json
import time
from adaption import Adaption

client = Adaption()

print("Uploading verilog_train_clean.jsonl (5,646 compiler-verified rows)...")
dataset = client.datasets.upload_file(
    "verilog_train_clean.jsonl",
    processing_mode="raw",
    column_mapping={
        "prompt": "enhanced_prompt",
        "completion": "enhanced_completion",
    },
)
dataset_id = dataset.dataset_id
print(f"Uploaded! Clean Dataset ID: {dataset_id}")

# Wait for Adaption to finish indexing the uploaded JSONL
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

print("\nEligible AutoScientist models:")
models_resp = client.autoscientist.list_models()
for m in models_resp.models:
    print(f"  - {m.id}")