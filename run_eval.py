import argparse
import concurrent.futures
import json
import os
import threading
import time
from adaption import Adaption
from eval_harness import evaluate_predictions, extract_verilog

if os.path.isdir(r"C:\iverilog\bin") and r"C:\iverilog\bin" not in os.environ.get("PATH", ""):
    os.environ["PATH"] = r"C:\iverilog\bin;" + os.environ.get("PATH", "")

SYSTEM_PROMPT = (
    "You are an expert Verilog-2001 RTL design and verification engineer. "
    "Diagnose the exact bugs under `### Diagnosis` and output the complete, "
    "synthesizable, zero-warning Verilog-2001 module in a ```verilog block under `### Fixed RTL`."
)


def query_one(client, model_id, item, temperature, top_p, max_tokens):
    last_err = None
    for attempt in range(3):
        try:
            stream = client.chat.completions.create(
                model=model_id,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": item["prompt"]},
                ],
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
                stream=True,
            )
            chunks = []
            for ch in stream:
                if ch.choices and ch.choices[0].delta and getattr(ch.choices[0].delta, "content", None):
                    chunks.append(ch.choices[0].delta.content)
            text = "".join(chunks).strip()
            if text:
                return item["id"], text
            last_err = RuntimeError("Empty content returned")
        except Exception as exc:
            last_err = exc
        time.sleep(2 * (attempt + 1))
    raise last_err


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, help="Model ID for inference")
    parser.add_argument("--bench", default="benchmark_60.jsonl")
    parser.add_argument("--preds", required=True, help="Output predictions JSONL")
    parser.add_argument("--report", required=True, help="Output graded JSON report")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--temperature", type=float, default=0.6)
    parser.add_argument("--top-p", type=float, default=0.95)
    parser.add_argument("--max-tokens", type=int, default=16384)
    parser.add_argument("--limit", type=int, default=0, help="0 = all 60 problems")
    args = parser.parse_args()

    with open(args.bench, "r", encoding="utf-8") as f:
        items = [json.loads(line) for line in f if line.strip()]
    if args.limit > 0:
        items = items[: args.limit]

    valid_rows = {}
    if os.path.exists(args.preds):
        with open(args.preds, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    row = json.loads(line)
                    comp = row.get("completion") or ""
                    if extract_verilog(comp):
                        valid_rows[row["id"]] = row
        with open(args.preds, "w", encoding="utf-8") as f:
            for row in valid_rows.values():
                f.write(json.dumps(row) + "\n")

    done_ids = set(valid_rows.keys())
    todo = [it for it in items if it["id"] not in done_ids]
    print(f"Model: {args.model} | Total: {len(items)} | Kept: {len(done_ids)} | Remaining: {len(todo)}")

    client = Adaption()
    lock = threading.Lock()

    with open(args.preds, "a", encoding="utf-8") as out_f:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(
                    query_one, client, args.model, it, args.temperature, args.top_p, args.max_tokens
                ): it["id"]
                for it in todo
            }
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
                    print(f"[{completed}/{len(items)}] {pid} done ({len(text)} chars)")

    if args.limit == 0:
        evaluate_predictions(args.bench, args.preds, args.report)


if __name__ == "__main__":
    main()