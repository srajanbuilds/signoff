import argparse
import concurrent.futures
import json
import os
import threading
from adaption import Adaption
from eval_harness import evaluate_predictions

SYSTEM_PROMPT = (
    "You are an expert Verilog-2001 RTL design and verification engineer. "
    "Diagnose the exact bugs under `### Diagnosis` and output the complete, "
    "synthesizable, zero-warning Verilog-2001 module in a ```verilog block under `### Fixed RTL`."
)


def query_one(client, model_id, item):
    resp = client.chat.completions.create(
        model=model_id,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": item["prompt"]},
        ],
        temperature=0.0,
        max_tokens=2048,
    )
    return item["id"], resp.choices[0].message.content


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, help="Model ID for inference")
    parser.add_argument("--bench", default="benchmark_60.jsonl")
    parser.add_argument("--preds", required=True, help="Output predictions JSONL")
    parser.add_argument("--report", required=True, help="Output graded JSON report")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=0, help="0 = all 60 problems")
    args = parser.parse_args()

    with open(args.bench, "r", encoding="utf-8") as f:
        items = [json.loads(line) for line in f if line.strip()]
    if args.limit > 0:
        items = items[: args.limit]

    done_ids = set()
    if os.path.exists(args.preds):
        with open(args.preds, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    done_ids.add(json.loads(line)["id"])

    todo = [it for it in items if it["id"] not in done_ids]
    print(f"Model: {args.model} | Total: {len(items)} | Remaining: {len(todo)}")

    client = Adaption()
    lock = threading.Lock()

    with open(args.preds, "a", encoding="utf-8") as out_f:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(query_one, client, args.model, it): it["id"] for it in todo}
            completed = len(done_ids)
            for fut in concurrent.futures.as_completed(futs):
                pid = futs[fut]
                try:
                    _, text = fut.result()
                except Exception as exc:
                    print(f"[ERROR] {pid}: {exc}")
                    text = ""
                with lock:
                    out_f.write(json.dumps({"id": pid, "completion": text}) + "\n")
                    out_f.flush()
                    completed += 1
                    print(f"[{completed}/{len(items)}] {pid} done")

    if args.limit == 0:
        evaluate_predictions(args.bench, args.preds, args.report)


if __name__ == "__main__":
    main()
