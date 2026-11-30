\# RTL-Debug-Bench: Compiler-Verified Verilog-2001 Debugging Pipeline



An execution-verified synthetic data, LoRA fine-tuning, and simulation benchmarking pipeline for improving LLM performance on synthesizable \*\*Verilog-2001\*\* RTL bug diagnosis and repair.



\## Pipeline Architecture



&#x20;   Synthetic Generation (Adaption)

&#x20;           │

&#x20;           ▼

&#x20;   Static Analysis Filter (iverilog -Wall -g2001 — zero warnings, no SV leakage, no no-op fixes)

&#x20;           │

&#x20;           ▼

&#x20;   LoRA SFT (Adaption AutoScientist — 120B-class models)

&#x20;           │

&#x20;           ▼

&#x20;   Execution Benchmarking (benchmark\_60.jsonl via iverilog + vvp Pass@1)



\## Artifacts



\* \*\*LoRA Checkpoint (`v1`):\*\* \[MishraJi1204/gpt-oss-120b-verilog-debug-v1-lora](https://huggingface.co/MishraJi1204/gpt-oss-120b-verilog-debug-v1-lora)

\* \*\*Held-Out Benchmark:\*\* \[MishraJi1204/verilog-rtl-debug-bench-60](https://huggingface.co/datasets/MishraJi1204/verilog-rtl-debug-bench-60) (60 Verilog-2001 problems: 20 Combinational, 20 Sequential, 20 Protocols)



\## Results



| Model | Recipe | AutoScientist WR | Eval Loss | Comb (/20) | Seq (/20) | Proto (/20) | Overall Pass@1 |

| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |

| Base `gpt-oss-120b` | Zero-shot | — | — | TBD | TBD | TBD | TBD |

| `v1` (`gpt-oss-120b` LoRA) | `r=4`, `alpha=8`, `q/v\_proj`, `lr=3e-5`, 1 epoch | \*\*50.24%\*\* (3/3 iters) | `1.57` | TBD | TBD | TBD | TBD |

| `v2` (`Qwen3.5-122B-A10B` LoRA) | `r=32`, `alpha=64`, `q/k/v/o\_proj`, 2 epochs (100% verified) | Pending | Pending | TBD | TBD | TBD | TBD |



\## Key Files



\* `benchmark\_60.jsonl` \& `build\_benchmark.py` — 60-problem held-out Verilog-2001 testbench suite.

\* `curate\_dataset.py` \& `audit\_leakage.py` — `iverilog -Wall -g2001` static filter and benchmark leakage checks.

\* `merge\_batch4.py` \& `launch\_v2\_qwen122b.py` — Large-batch filtering, deduplication, and `v2` Qwen-122B launcher.

\* `run\_eval.py` — Simulation-based Pass@1 evaluator (`iverilog` + `vvp`).

\* `watch.py` — Live monitor for background dataset generation and AutoScientist runs.

