import json
from adaption import Adaption

client = Adaption()

PROMPT = """
Generate an instruction-tuning dataset for debugging and fixing synthesizable Verilog-2001 RTL modules.

Each prompt must provide:
1. A concise hardware specification (exact module name, ports, and expected behavior).
2. A buggy Verilog-2001 module (15 to 70 lines) containing 1 to 2 realistic RTL bugs:
   - Unintended latch inference (missing else/default in combinational always @(*) blocks)
   - Blocking (=) vs non-blocking (<=) assignment misuse
   - Incomplete sensitivity lists or active-low/active-high reset bugs
   - Bit-width truncation or signedness mismatch
   - Multiple drivers on the same signal
   - Non-synthesizable constructs (# delays or initial blocks in synthesizable logic)

Each completion must contain exactly two markdown sections:
### Diagnosis
2-3 concise bullet points naming the exact bug class and why it fails synthesis or simulation.

### Fixed RTL
A complete, standalone, synthesizable Verilog-2001 module inside a ```verilog code block.
It must strictly preserve the exact module name and port list, fix all bugs, and pass strict linting with zero latches or width warnings.

Cover diverse digital circuits: ALUs, priority encoders, barrel shifters, counters, Mealy/Moore FSMs (sequence detectors, traffic lights, vending machines), synchronous FIFOs, and UART/SPI blocks.
"""

dataset = client.datasets.invent(
    name="Verilog RTL Debugger Pilot v1",
    dataset_prompt=PROMPT,
    rows=100,
    training_type="instruction_dataset",
)

dataset_id = dataset.id
print(f"Started! Dataset ID: {dataset_id} | Status: {dataset.status}")

record = client.datasets.wait_for_completion(dataset_id)
print(f"Done! Generated {record.row_count} rows.")

client.datasets.download(
    dataset_id,
    file_format="jsonl",
).write_to_file("verilog_pilot_100.jsonl")

print("Saved to verilog_pilot_100.jsonl\n")

# Print the first row to inspect quality
with open("verilog_pilot_100.jsonl", "r", encoding="utf-8") as f:
    first_row = json.loads(f.readline())

print("--- SAMPLE ROW 1 ---")
print(json.dumps(first_row, indent=2))