import concurrent.futures
import json
import os
import re
import subprocess
import tempfile
import urllib.request
from adaption import Adaption

BASE_DS_ID = "7af721ca-048a-4895-9932-d3833ff9d800"
BATCH4_ID = "a5f0127d-2d1e-47ba-a92e-5ff86b0f4957"
BASE_LOCAL = "verilog_train_final.jsonl"
BATCH4_LOCAL = "batch4_raw.jsonl"
OUT_MERGED = "verilog_train_v2.jsonl"

VERILOG_BLOCK_RE = re.compile(r"```(?:verilog|systemverilog|v)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
SV_LEAK_RE = re.compile(r"\b(always_ff|always_comb|always_latch|logic|typedef|enum|interface|bit)\b")


def download_dataset(client, dataset_id, out_path):
    if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
        print(f"Using existing local file: {out_path}")
        return
    print(f"Downloading {dataset_id} -> {out_path} ...")
    res = client.datasets.download(dataset_id)
    if isinstance(res, (bytes, bytearray)):
        open(out_path, "wb").write(res)
    elif isinstance(res, str):
        if res.startswith("http"):
            urllib.request.urlretrieve(res, out_path)
        else:
            open(out_path, "w", encoding="utf-8").write(res)
    elif hasattr(res, "content"):
        open(out_path, "wb").write(res.content)
    elif hasattr(res, "url") and res.url:
        urllib.request.urlretrieve(res.url, out_path)
    elif hasattr(res, "read"):
        open(out_path, "wb").write(res.read())
    else:
        raise RuntimeError(f"Unexpected download response type: {type(res)} -> {res}")
    print(f"Saved {out_path} ({os.path.getsize(out_path):,} bytes)")


def normalize_row(row):
    prompt = row.get("enhanced_prompt") or row.get("prompt") or ""
    completion = row.get("enhanced_completion") or row.get("completion") or ""
    return prompt.strip(), completion.strip()


def extract_rtl(text):
    blocks = VERILOG_BLOCK_RE.findall(text)
    return blocks[-1].strip() if blocks else ""


def strip_ws(code):
    return re.sub(r"\s+", "", code)


def lint_one(row):
    prompt, completion = normalize_row(row)
    if not prompt or not completion:
        return None
    if "### Diagnosis" not in completion or "### Fixed RTL" not in completion:
        return None

    fixed_rtl = extract_rtl(completion)
    if not fixed_rtl or "module " not in fixed_rtl or "endmodule" not in fixed_rtl:
        return None
    if SV_LEAK_RE.search(fixed_rtl):
        return None

    buggy_rtl = extract_rtl(prompt)
    if buggy_rtl and strip_ws(buggy_rtl) == strip_ws(fixed_rtl):
        return None

    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "dut.v")
        out = os.path.join(td, "dut.vvp")
        with open(src, "w", encoding="utf-8") as f:
            f.write(fixed_rtl + "\n")
        try:
            proc = subprocess.run(
                ["iverilog", "-Wall", "-g2001", "-o", out, src],
                capture_output=True,
                text=True,
                timeout=5,
            )
        except subprocess.TimeoutExpired:
            return None
        if proc.returncode != 0 or proc.stderr.strip() != "":
            return None

    return {"prompt": prompt, "completion": completion, "_key": strip_ws(fixed_rtl)}


def load_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main():
    client = Adaption()

    status = client.datasets.get_status(BATCH4_ID)
    if status.status != "succeeded":
        print(f"Batch 4 is not finished yet (status={status.status}). Run again once it hits 'succeeded'.")
        return

    download_dataset(client, BASE_DS_ID, BASE_LOCAL)
    download_dataset(client, BATCH4_ID, BATCH4_LOCAL)

    base_rows = load_jsonl(BASE_LOCAL)
    b4_rows = load_jsonl(BATCH4_LOCAL)
    print(f"Loaded base: {len(base_rows):,} rows | batch4 raw: {len(b4_rows):,} rows")

    seen = set()
    merged = []
    for r in base_rows:
        p, c = normalize_row(r)
        if p and c:
            key = strip_ws(extract_rtl(c) or c)
            seen.add(key)
            merged.append({"prompt": p, "completion": c})

    workers = min(16, (os.cpu_count() or 4) * 2)
    print(f"Linting {len(b4_rows):,} batch4 rows with {workers} parallel iverilog workers...")

    kept = 0
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for res in pool.map(lint_one, b4_rows):
            done += 1
            if res and res["_key"] not in seen:
                seen.add(res["_key"])
                merged.append({"prompt": res["prompt"], "completion": res["completion"]})
                kept += 1
            if done % 2500 == 0 or done == len(b4_rows):
                print(f"  Progress: {done:,}/{len(b4_rows):,} | Clean kept: {kept:,} | Total merged: {len(merged):,}")

    with open(OUT_MERGED, "w", encoding="utf-8") as f:
        for r in merged:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"\nDONE -> {OUT_MERGED} ({len(merged):,} verified rows)")
    if len(merged) >= 10000:
        print("10,000+ row gate CLEARED for Qwen/Qwen3.5-122B-A10B and NVIDIA-Nemotron-3-Super-120B.")
    else:
        print(f"Note: {10000 - len(merged):,} rows short of 10,000 (can bridge with small domain augmentation if needed).")

    ans = input("Upload verilog_train_v2.jsonl to Adaption now? (y/n): ").strip().lower()
    if ans == "y":
        up = client.datasets.upload(file=OUT_MERGED, name="verilog_train_v2_clean")
        print(f"Uploaded Dataset ID: {up.id} | Status: {up.status}")


if __name__ == "__main__":
    main()