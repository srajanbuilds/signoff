# Signoff: Execution-Verified Verilog-2001 RTL Debugging

**Signoff** is an execution-verified synthetic data, LoRA fine-tuning, and simulation benchmarking pipeline for synthesizable **Verilog-2001** RTL bug diagnosis and repair.

## Pipeline Architecture

    Synthetic Generation (Adaption)
            │
            ▼
    Static Analysis Filter (iverilog -Wall -g2001 — zero warnings, no SV leakage, no no-op fixes)
            │
            ▼
    LoRA SFT (Adaption AutoScientist — 120B-class models)
            │
            ▼
    Execution Benchmarking (Signoff-Bench-60 via iverilog + vvp Pass@1)

## Artifacts

* **Signoff-120B-v1 (LoRA):** [MishraJi1204/signoff-120b-v1-lora](https://huggingface.co/MishraJi1204/signoff-120b-v1-lora)
- **Kaggle Models (`v1-lora`):** https://www.kaggle.com/models/mishraji1204/signoff-120b-v1
* **Signoff-Bench-60 (Benchmark):** [MishraJi1204/signoff-bench-60](https://huggingface.co/datasets/MishraJi1204/signoff-bench-60) (60 Verilog-2001 problems: 20 Combinational, 20 Sequential, 20 Protocols)

## Results

| Model | Recipe | AutoScientist WR | Eval Loss | Comb (/20) | Seq (/20) | Proto (/20) | Overall Pass@1 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `Qwen3.5-397B` (Hosted Baseline) | Zero-shot (thinking) | — | — | 19/20 | 20/20 | 19/20 | **96.67%** |
| Base `gpt-oss-120b` | Zero-shot | — | — | TBD | TBD | TBD | TBD |
| `Signoff-120B-v1` (`gpt-oss-120b` LoRA) | `r=4`, `alpha=8`, `q/v_proj`, `lr=3e-5`, 1 epoch | **50.24%** (3/3 iters) | `1.57` | TBD | TBD | TBD | TBD |
| `Signoff-122B-v2` (`Qwen3.5-122B-A10B` LoRA) | `r=32`, `alpha=64`, `q/k/v/o_proj`, 2 epochs (100% verified) | Pending | Pending | TBD | TBD | TBD | TBD |

## Key Files

* `benchmark_60.jsonl` & `build_benchmark.py` — 60-problem held-out Verilog-2001 testbench suite (`Signoff-Bench-60`).
* `curate_dataset.py` & `audit_leakage.py` — `iverilog -Wall -g2001` static filter and benchmark leakage checks.
* `merge_batch4.py` & `launch_v2_qwen122b.py` — Large-batch filtering, deduplication, and `Signoff-122B-v2` launcher.
* `run_eval.py` & `eval_harness.py` — Streaming inference runner and simulation-based Pass@1 grader (`iverilog -Wall -g2001` + `vvp`).
* `watch.py` — Live monitor for background dataset generation and AutoScientist runs.
