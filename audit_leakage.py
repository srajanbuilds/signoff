import json, re

LEAK_PATTERNS = [
    r"actually correct",
    r"let'?s introduce a bug",
    r"satisfy the prompt",
    r"buggy[\"']?\s+fix context",
    r"as an ai",
    r"for the sake of this (?:prompt|exercise)",
]
leak_re = re.compile("|".join(LEAK_PATTERNS), re.IGNORECASE)

total = leak = noop = 0
with open("verilog_train_clean.jsonl", encoding="utf-8") as f:
    for line in f:
        total += 1
        r = json.loads(line)
        p, c = r.get("enhanced_prompt", ""), r.get("enhanced_completion", "")
        if leak_re.search(p) or leak_re.search(c):
            leak += 1
        pm = re.search(r"```(?:verilog|systemverilog)?\s*(.*?)```", p, re.S | re.I)
        cm = re.search(r"```(?:verilog|systemverilog)?\s*(.*?)```", c, re.S | re.I)
        if pm and cm and re.sub(r"\s+", "", pm.group(1)) == re.sub(r"\s+", "", cm.group(1)):
            noop += 1

print(f"Total clean rows: {total}")
print(f"Meta-leakage rows: {leak} ({leak/total*100:.2f}%)")
print(f"Identical no-op rows: {noop} ({noop/total*100:.2f}%)")
