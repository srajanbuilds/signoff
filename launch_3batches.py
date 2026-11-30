import json
from adaption import Adaption

client = Adaption()

ROWS_PER_BATCH = 2000

COMMON_RULES = """
Each completion must contain exactly two markdown sections:
### Diagnosis
2-3 concise bullet points naming the exact bug class and why it fails synthesis or simulation.

### Fixed RTL
A complete, standalone, synthesizable Verilog-2001 module inside a ```verilog code block.
Strict requirements for the fixed RTL:
- Preserve the exact module name, parameters, and port list from the buggy module.
- Match all numeric literal widths strictly (e.g., 3'b000, not unsized 0) to avoid truncation warnings.
- Avoid placing unpacked register arrays inside combinational always @(*) blocks.
- Ensure it compiles with zero warnings under `iverilog -Wall -g2001`.
"""

BATCHES = [
    {
        "key": "batch1_comb_arith",
        "name": "Verilog RTL Debugger - Batch 1 Combinational (2000)",
        "prompt": f"""
Generate a high-quality instruction-tuning dataset for debugging and fixing synthesizable Verilog-2001 combinational and arithmetic RTL modules.

Each prompt must provide:
1. A concise hardware specification (exact module name, ports, parameters if any, and expected behavior).
2. A buggy Verilog-2001 module (20 to 70 lines) containing 1 to 2 realistic bugs:
   - Unintended latch inference (missing else/default in combinational always @(*) blocks)
   - Incomplete sensitivity lists
   - Bit-width truncation, unsized literals, or signed/unsigned arithmetic mismatches
   - Multiple drivers on the same net/register
   - Priority logic errors or combinational loops

Cover diverse combinational circuits: ALUs, ripple/carry-lookahead adders, signed multipliers, barrel shifters, priority encoders, binary/Gray/BCD converters, comparators, parity and CRC calculators, multiplexers, and 7-segment/address decoders.
{COMMON_RULES}
""",
    },
    {
        "key": "batch2_seq_fsm",
        "name": "Verilog RTL Debugger - Batch 2 Sequential & FSM (2000)",
        "prompt": f"""
Generate a high-quality instruction-tuning dataset for debugging and fixing synthesizable Verilog-2001 sequential and FSM RTL modules.

Each prompt must provide:
1. A concise hardware specification (exact module name, ports, clock/reset polarity, and expected behavior).
2. A buggy Verilog-2001 module (25 to 80 lines) containing 1 to 2 realistic bugs:
   - Blocking (=) vs non-blocking (<=) assignment misuse in sequential or combinational blocks
   - Active-high vs active-low asynchronous/synchronous reset bugs or missing reset initialization
   - FSM unreachable states, missing default state recovery, or state encoding width bugs
   - Non-synthesizable constructs (# delays or initial blocks used for hardware reset)
   - Off-by-one counter wrap-around or enable/load priority bugs

Cover diverse sequential circuits: Mealy and Moore FSMs (overlapping/non-overlapping sequence detectors, vending machines, traffic light controllers, elevator controllers), round-robin and fixed-priority arbiters, up/down/loadable counters, Gray/ring/Johnson counters, LFSRs, universal shift registers, and PWM/clock-divider blocks.
{COMMON_RULES}
""",
    },
    {
        "key": "batch3_subsystems",
        "name": "Verilog RTL Debugger - Batch 3 Subsystems & Protocols (2000)",
        "prompt": f"""
Generate a high-quality instruction-tuning dataset for debugging and fixing synthesizable Verilog-2001 subsystem, memory, and protocol RTL modules.

Each prompt must provide:
1. A concise hardware specification (exact module name, ports, parameters, and protocol/timing behavior).
2. A buggy Verilog-2001 module (30 to 90 lines) containing 1 to 2 realistic bugs:
   - FIFO full/empty flag logic errors or pointer bit-width wrap-around bugs
   - Handshake protocol bugs (AXI-Stream valid/ready deadlocks or dropped beats)
   - Clock-domain crossing (CDC) 2-flop synchronizer bugs or missing reset sync
   - Mixed blocking/non-blocking race conditions across interacting blocks
   - Unintended latches, bit-width truncation, or multiple drivers in control datapaths

Cover diverse hardware subsystems: synchronous FIFOs, single-port and simple dual-port synchronous RAMs, 2-flop CDC synchronizers, pulse/edge detectors, button debouncers, AXI-Stream skid buffers and valid/ready pipelines, UART TX/RX engines, SPI master/slave controllers, and I2C start/stop/bit-shift controllers.
{COMMON_RULES}
""",
    },
]

# Step 1: Price all 3 batches before spending anything
total_est = 0.0
available = 0.0
print("Estimating credit cost for 3 x 2,000 rows...")
for b in BATCHES:
    est = client.datasets.invent(
        dataset_prompt=b["prompt"],
        rows=ROWS_PER_BATCH,
        training_type="instruction_dataset", subdomains=["science.electrical_engineering", "technology.hardware"],
        estimate=True,
    )
    total_est += est.estimated_credits
    available = est.available_credits
    print(f"  {b['key']}: {est.estimated_credits} credits")

print(f"\nTotal estimated credits: {total_est} | Available credits: {available}")
confirm = input("Launch all 3 batches now? (y/n): ").strip().lower()
if confirm != "y":
    print("Cancelled. Zero credits spent.")
    raise SystemExit(0)

# Step 2: Launch all 3 asynchronously and save IDs
launched = {}
for b in BATCHES:
    ds = client.datasets.invent(
        name=b["name"],
        dataset_prompt=b["prompt"],
        rows=ROWS_PER_BATCH,
        training_type="instruction_dataset", subdomains=["science.electrical_engineering", "technology.hardware"],
    )
    launched[b["key"]] = {
        "id": ds.id,
        "name": b["name"],
        "status": ds.status,
    }
    print(f"Started {b['key']} -> ID: {ds.id} | Status: {ds.status}")

with open("batch_ids.json", "w", encoding="utf-8") as f:
    json.dump(launched, f, indent=2)

print("\nSaved all 3 Dataset IDs to batch_ids.json. You can safely close PowerShell now.")
