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

estimate = client.datasets.invent(
    dataset_prompt=PROMPT,
    rows=100,
    estimate=True,
)

print(f"Estimated credits: {estimate.estimated_credits} | Available credits: {estimate.available_credits}")