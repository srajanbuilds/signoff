from adaption import Adaption

PROMPT = (
    "A dataset of advanced synthesizable Verilog-2001 RTL debugging tasks. "
    "Each prompt provides a clear specification and a buggy Verilog-2001 module "
    "covering complex hardware blocks: asynchronous FIFOs with Gray-code pointers, "
    "clock domain crossing (CDC) 2-FF synchronizers and pulse synchronizers, "
    "AXI-Stream / AXI4-Lite handshakes, round-robin and weighted arbiters, "
    "SPI/UART/I2C controllers, pipelined signed DSP multipliers, and multi-state FSMs. "
    "Bugs must be non-trivial functional or synthesis defects (race conditions, "
    "blocking vs non-blocking errors, latch inference, width/sign truncation, "
    "reset polarity mistakes, deadlock/backpressure bugs, or off-by-one wrap logic). "
    "Each completion must contain `### Diagnosis` explaining the exact bug(s) "
    "and `### Fixed RTL` with the complete, zero-warning, synthesizable Verilog-2001 module "
    "inside a ```verilog code block."
)

client = Adaption()

# 1. Price 1,000 rows to get exact credit rate and live balance
probe = client.datasets.invent(
    dataset_prompt=PROMPT,
    rows=1000,
    training_type="instruction_dataset",
    subdomains=["technology.hardware"],
    estimate=True,
)
rate_per_row = probe.estimated_credits / 1000.0
avail = probe.available_credits
max_rows = int((avail * 0.98) / rate_per_row)
max_rows = (max_rows // 100) * 100  # clean multiple of 100

# 2. Verify exact quote for max_rows
final_est = client.datasets.invent(
    dataset_prompt=PROMPT,
    rows=max_rows,
    training_type="instruction_dataset",
    subdomains=["technology.hardware"],
    estimate=True,
)
print(f"Available credits : {final_est.available_credits}")
print(f"Target rows       : {max_rows}")
print(f"Estimated credits : {final_est.estimated_credits}")

confirm = input("Launch this batch? (y/n): ").strip().lower()
if confirm == "y":
    ds = client.datasets.invent(
        name="verilog_hard_batch4",
        dataset_prompt=PROMPT,
        rows=max_rows,
        training_type="instruction_dataset",
        subdomains=["technology.hardware"],
    )
    print(f"Launched Dataset ID: {ds.id} | Status: {ds.status}")
else:
    print("Cancelled.")