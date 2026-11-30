import json
import os
import subprocess
import tempfile

PROBLEMS = []


def add_problem(pid, category, bug_class, spec, buggy_rtl, gold_rtl, testbench):
    prompt = (
        f"You are debugging a synthesizable Verilog-2001 module.\n\n"
        f"Specification:\n{spec}\n\n"
        f"Buggy Code:\n```verilog\n{buggy_rtl.strip()}\n```\n\n"
        f"Diagnose the exact RTL bug(s) under `### Diagnosis` and provide the corrected, "
        f"synthesizable, zero-warning Verilog-2001 module under `### Fixed RTL`."
    )
    PROBLEMS.append({
        "id": pid,
        "category": category,
        "bug_class": bug_class,
        "prompt": prompt,
        "buggy_rtl": buggy_rtl.strip(),
        "gold_rtl": gold_rtl.strip(),
        "testbench": testbench.strip(),
    })


# =====================================================================
# CATEGORY 1: COMBINATIONAL & ARITHMETIC (20 problems)
# =====================================================================

# 1-4: Signed Saturating Adder (4, 6, 8, 12 bit)
for idx, (W, bug_kind) in enumerate([
    (4, "wrap_no_saturation"),
    (6, "swapped_clamp_polarity"),
    (8, "unsigned_overflow_check"),
    (12, "truncated_sign_check"),
], start=1):
    name = f"sat_add_s{W}"
    max_p = (1 << (W - 1)) - 1
    min_n = -(1 << (W - 1))
    gold = f"""
module {name} (
    input signed [{W-1}:0] a,
    input signed [{W-1}:0] b,
    output reg signed [{W-1}:0] sum
);
    reg [{W}:0] ext_sum;
    always @(*) begin
        ext_sum = {{a[{W-1}], a}} + {{b[{W-1}], b}};
        if (ext_sum[{W}] != ext_sum[{W-1}]) begin
            if (ext_sum[{W}] == 1'b0)
                sum = {{1'b0, {{{W-1}{{1'b1}}}}}};
            else
                sum = {{1'b1, {{{W-1}{{1'b0}}}}}};
        end else begin
            sum = ext_sum[{W-1}:0];
        end
    end
endmodule
"""
    if bug_kind == "wrap_no_saturation":
        buggy = f"""
module {name} (
    input signed [{W-1}:0] a,
    input signed [{W-1}:0] b,
    output reg signed [{W-1}:0] sum
);
    always @(*) begin
        sum = a + b;
    end
endmodule
"""
    elif bug_kind == "swapped_clamp_polarity":
        buggy = f"""
module {name} (
    input signed [{W-1}:0] a,
    input signed [{W-1}:0] b,
    output reg signed [{W-1}:0] sum
);
    reg [{W}:0] ext_sum;
    always @(*) begin
        ext_sum = {{a[{W-1}], a}} + {{b[{W-1}], b}};
        if (ext_sum[{W}] != ext_sum[{W-1}]) begin
            if (ext_sum[{W}] == 1'b0)
                sum = {{1'b1, {{{W-1}{{1'b0}}}}}};
            else
                sum = {{1'b0, {{{W-1}{{1'b1}}}}}};
        end else begin
            sum = ext_sum[{W-1}:0];
        end
    end
endmodule
"""
    elif bug_kind == "unsigned_overflow_check":
        buggy = f"""
module {name} (
    input signed [{W-1}:0] a,
    input signed [{W-1}:0] b,
    output reg signed [{W-1}:0] sum
);
    reg [{W}:0] ext_sum;
    always @(*) begin
        ext_sum = {{1'b0, a}} + {{1'b0, b}};
        if (ext_sum[{W}])
            sum = {{1'b0, {{{W-1}{{1'b1}}}}}};
        else
            sum = ext_sum[{W-1}:0];
    end
endmodule
"""
    else:
        buggy = f"""
module {name} (
    input signed [{W-1}:0] a,
    input signed [{W-1}:0] b,
    output reg signed [{W-1}:0] sum
);
    reg signed [{W-1}:0] raw_sum;
    always @(*) begin
        raw_sum = a + b;
        if (a[{W-1}] == b[{W-1}] && raw_sum[{W-1}] == a[{W-1}])
            sum = {{1'b0, {{{W-1}{{1'b1}}}}}};
        else
            sum = raw_sum;
    end
endmodule
"""
    tb = f"""
module tb;
    reg signed [{W-1}:0] a, b;
    wire signed [{W-1}:0] sum;
    integer exp_val;
    {name} dut(.a(a), .b(b), .sum(sum));
    task chk;
        input signed [{W-1}:0] va, vb;
        begin
            a = va; b = vb; #1;
            exp_val = va + vb;
            if (exp_val > {max_p}) exp_val = {max_p};
            if (exp_val < {min_n}) exp_val = {min_n};
            if (sum !== exp_val[{W-1}:0]) begin
                $display("FAIL a=%0d b=%0d got=%0d exp=%0d", va, vb, sum, exp_val);
                $finish;
            end
        end
    endtask
    initial begin
        chk({max_p}, 1);
        chk({max_p}, {max_p});
        chk({min_n}, -1);
        chk({min_n}, {min_n});
        chk(3, 2);
        chk(-3, 2);
        chk(-3, -2);
        chk(0, 0);
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"comb_{idx:02d}", "combinational", bug_kind,
        f"- Module: `{name}`\n- Ports: `input signed [{W-1}:0] a, b`, `output reg signed [{W-1}:0] sum`\n"
        f"- Behavior: Signed {W}-bit saturating addition. Clamp positive overflow to +{max_p} and negative overflow to {min_n}.",
        buggy, gold, tb
    )

# 5-8: Priority Encoder (4-bit MSB, 8-bit MSB, 4-bit LSB, 8-bit LSB)
for idx, (W, P, msb_first, bug_kind) in enumerate([
    (4, 2, True, "valid_always_high_latch"),
    (8, 3, True, "inverted_priority_order"),
    (4, 2, False, "off_by_one_index"),
    (8, 3, False, "missing_default_latch"),
], start=5):
    name = f"penc_{W}b_{'msb' if msb_first else 'lsb'}"
    if msb_first:
        branches = "\n        ".join(
            f"{'if' if i == W-1 else 'else if'} (din[{i}]) begin pos = {P}'d{i}; valid = 1'b1; end"
            for i in range(W - 1, -1, -1)
        )
    else:
        branches = "\n        ".join(
            f"{'if' if i == 0 else 'else if'} (din[{i}]) begin pos = {P}'d{i}; valid = 1'b1; end"
            for i in range(W)
        )
    gold = f"""
module {name} (
    input [{W-1}:0] din,
    output reg [{P-1}:0] pos,
    output reg valid
);
    always @(*) begin
        pos = {P}'d0;
        valid = 1'b0;
        {branches}
    end
endmodule
"""
    if bug_kind == "valid_always_high_latch":
        buggy = f"""
module {name} (
    input [{W-1}:0] din,
    output reg [{P-1}:0] pos,
    output reg valid
);
    always @(din) begin
        if (din[3]) pos = 2'd3;
        else if (din[2]) pos = 2'd2;
        else if (din[1]) pos = 2'd1;
        else if (din[0]) pos = 2'd0;
        valid = 1'b1;
    end
endmodule
"""
    elif bug_kind == "inverted_priority_order":
        inv_b = "\n        ".join(
            f"{'if' if i == 0 else 'else if'} (din[{i}]) begin pos = {P}'d{i}; valid = 1'b1; end"
            for i in range(W)
        )
        buggy = f"""
module {name} (
    input [{W-1}:0] din,
    output reg [{P-1}:0] pos,
    output reg valid
);
    always @(*) begin
        pos = {P}'d0;
        valid = 1'b0;
        {inv_b}
    end
endmodule
"""
    elif bug_kind == "off_by_one_index":
        buggy = f"""
module {name} (
    input [{W-1}:0] din,
    output reg [{P-1}:0] pos,
    output reg valid
);
    always @(*) begin
        pos = 2'd0;
        valid = 1'b0;
        if (din[0]) begin pos = 2'd1; valid = 1'b1; end
        else if (din[1]) begin pos = 2'd2; valid = 1'b1; end
        else if (din[2]) begin pos = 2'd3; valid = 1'b1; end
        else if (din[3]) begin pos = 2'd0; valid = 1'b1; end
    end
endmodule
"""
    else:
        buggy = f"""
module {name} (
    input [{W-1}:0] din,
    output reg [{P-1}:0] pos,
    output reg valid
);
    always @(*) begin
        {branches}
    end
endmodule
"""
    tb = f"""
module tb;
    reg [{W-1}:0] din;
    wire [{P-1}:0] pos;
    wire valid;
    integer k, b, exp_p, exp_v;
    {name} dut(.din(din), .pos(pos), .valid(valid));
    initial begin
        for (k = 0; k < (1 << {W}); k = k + 1) begin
            din = k[{W-1}:0]; #1;
            exp_p = 0; exp_v = 0;
            for (b = {'0; b < ' + str(W) + '; b = b + 1' if msb_first else str(W-1) + '; b >= 0; b = b - 1'}) begin
                if (din[b]) begin exp_p = b; exp_v = 1; end
            end
            if (valid !== exp_v[0] || (exp_v && pos !== exp_p[{P-1}:0]) || (!exp_v && pos !== {P}'d0)) begin
                $display("FAIL din=%b got=(%0d,%0d) exp=(%0d,%0d)", din, pos, valid, exp_p, exp_v);
                $finish;
            end
        end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"comb_{idx:02d}", "combinational", bug_kind,
        f"- Module: `{name}`\n- Ports: `input [{W-1}:0] din`, `output reg [{P-1}:0] pos`, `output reg valid`\n"
        f"- Behavior: {W}-bit {'MSB-first' if msb_first else 'LSB-first'} priority encoder. When `din == 0`, set `valid = 0` and `pos = 0`.",
        buggy, gold, tb
    )

# 9-12: Signed Multiplier (4, 5, 6, 8 bit)
for idx, (W, bug_kind) in enumerate([
    (4, "unsigned_operand_mult"),
    (5, "width_truncation_intermediate"),
    (6, "missing_sign_extension_shift"),
    (8, "unsigned_b_in_product"),
], start=9):
    name = f"smult_{W}x{W}"
    gold = f"""
module {name} (
    input signed [{W-1}:0] a,
    input signed [{W-1}:0] b,
    output signed [{2*W-1}:0] prod
);
    assign prod = a * b;
endmodule
"""
    if bug_kind == "unsigned_operand_mult":
        buggy = f"""
module {name} (
    input signed [{W-1}:0] a,
    input signed [{W-1}:0] b,
    output signed [{2*W-1}:0] prod
);
    wire [{W-1}:0] ua = a;
    wire [{W-1}:0] ub = b;
    assign prod = ua * ub;
endmodule
"""
    elif bug_kind == "width_truncation_intermediate":
        buggy = f"""
module {name} (
    input signed [{W-1}:0] a,
    input signed [{W-1}:0] b,
    output signed [{2*W-1}:0] prod
);
    wire signed [{W-1}:0] tmp = a * b;
    assign prod = tmp;
endmodule
"""
    elif bug_kind == "missing_sign_extension_shift":
        buggy = f"""
module {name} (
    input signed [{W-1}:0] a,
    input signed [{W-1}:0] b,
    output reg signed [{2*W-1}:0] prod
);
    integer i;
    always @(*) begin
        prod = {2*W}'sd0;
        for (i = 0; i < {W}; i = i + 1)
            if (b[i]) prod = prod + ({{{W}{{1'b0}}, a}} << i);
    end
endmodule
"""
    else:
        buggy = f"""
module {name} (
    input signed [{W-1}:0] a,
    input signed [{W-1}:0] b,
    output signed [{2*W-1}:0] prod
);
    wire [{W-1}:0] ub = b;
    assign prod = a * ub;
endmodule
"""
    tb = f"""
module tb;
    reg signed [{W-1}:0] a, b;
    wire signed [{2*W-1}:0] prod;
    integer exp_p;
    {name} dut(.a(a), .b(b), .prod(prod));
    task chk;
        input signed [{W-1}:0] va, vb;
        begin
            a = va; b = vb; #1;
            exp_p = va * vb;
            if (prod !== exp_p[{2*W-1}:0]) begin
                $display("FAIL a=%0d b=%0d got=%0d exp=%0d", va, vb, prod, exp_p);
                $finish;
            end
        end
    endtask
    initial begin
        chk(0, 0); chk(3, 4); chk(-3, 4); chk(3, -4); chk(-3, -4);
        chk(-{1<<(W-1)}, -1); chk({(1<<(W-1))-1}, -{(1<<(W-1))-1});
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"comb_{idx:02d}", "combinational", bug_kind,
        f"- Module: `{name}`\n- Ports: `input signed [{W-1}:0] a, b`, `output signed [{2*W-1}:0] prod`\n"
        f"- Behavior: Full-precision {W}x{W} signed multiplier (`prod = a * b`).",
        buggy, gold, tb
    )

# 13-16: Barrel Shifter (8b LSL, 8b ASR, 16b LSR, 16b ASR)
for idx, (W, S, mode, bug_kind) in enumerate([
    (8, 3, "lsl", "wrong_shift_direction"),
    (8, 3, "asr", "logical_instead_of_arith_shift"),
    (16, 4, "lsr", "arith_instead_of_logical_shift"),
    (16, 4, "asr", "unsigned_port_breaks_asr"),
], start=13):
    name = f"bshift_{W}b_{mode}"
    is_signed = (mode == "asr")
    st = "signed " if is_signed else ""
    op = {"lsl": "<<", "lsr": ">>", "asr": ">>>"}[mode]
    gold = f"""
module {name} (
    input {st}[{W-1}:0] din,
    input [{S-1}:0] shamt,
    output {st}[{W-1}:0] dout
);
    assign dout = din {op} shamt;
endmodule
"""
    if bug_kind == "wrong_shift_direction":
        buggy = gold.replace("<<", ">>")
    elif bug_kind == "logical_instead_of_arith_shift":
        buggy = gold.replace(">>>", ">>")
    elif bug_kind == "arith_instead_of_logical_shift":
        buggy = f"""
module {name} (
    input [{W-1}:0] din,
    input [{S-1}:0] shamt,
    output [{W-1}:0] dout
);
    wire signed [{W-1}:0] sdin = din;
    assign dout = sdin >>> shamt;
endmodule
"""
    else:
        buggy = f"""
module {name} (
    input [{W-1}:0] din,
    input [{S-1}:0] shamt,
    output [{W-1}:0] dout
);
    assign dout = din >>> shamt;
endmodule
"""
    tb = f"""
module tb;
    reg {st}[{W-1}:0] din;
    reg [{S-1}:0] shamt;
    wire {st}[{W-1}:0] dout;
    reg {st}[{W-1}:0] exp_d;
    integer s;
    {name} dut(.din(din), .shamt(shamt), .dout(dout));
    initial begin
        for (s = 0; s < {W}; s = s + 1) begin
            din = {W}'h{'A5' if W == 8 else '80F5'}; shamt = s[{S-1}:0]; #1;
            exp_d = din {op} shamt;
            if (dout !== exp_d) begin
                $display("FAIL din=%h s=%0d got=%h exp=%h", din, s, dout, exp_d);
                $finish;
            end
        end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"comb_{idx:02d}", "combinational", bug_kind,
        f"- Module: `{name}`\n- Ports: `input {st}[{W-1}:0] din`, `input [{S-1}:0] shamt`, `output {st}[{W-1}:0] dout`\n"
        f"- Behavior: {W}-bit combinational barrel shifter performing {mode.upper()} (`{op}`).",
        buggy, gold, tb
    )

# 17-20: Gray <-> Binary Converters (4b G2B, 8b G2B, 4b B2G, 8b B2G)
for idx, (W, g2b, bug_kind) in enumerate([
    (4, True, "b2g_formula_used_for_g2b"),
    (8, True, "wrong_loop_direction_g2b"),
    (4, False, "left_shift_instead_of_right"),
    (8, False, "dropped_msb_in_b2g"),
], start=17):
    name = f"{'g2b' if g2b else 'b2g'}_{W}b"
    if g2b:
        gold = f"""
module {name} (
    input [{W-1}:0] din,
    output reg [{W-1}:0] dout
);
    integer i;
    always @(*) begin
        dout[{W-1}] = din[{W-1}];
        for (i = {W-2}; i >= 0; i = i - 1)
            dout[i] = dout[i+1] ^ din[i];
    end
endmodule
"""
    else:
        gold = f"""
module {name} (
    input [{W-1}:0] din,
    output [{W-1}:0] dout
);
    assign dout = din ^ (din >> 1);
endmodule
"""
    if bug_kind == "b2g_formula_used_for_g2b":
        buggy = f"""
module {name} (
    input [{W-1}:0] din,
    output [{W-1}:0] dout
);
    assign dout = din ^ (din >> 1);
endmodule
"""
    elif bug_kind == "wrong_loop_direction_g2b":
        buggy = f"""
module {name} (
    input [{W-1}:0] din,
    output reg [{W-1}:0] dout
);
    integer i;
    always @(*) begin
        dout = {W}'d0;
        dout[{W-1}] = din[{W-1}];
        for (i = 0; i < {W-1}; i = i + 1)
            dout[i] = dout[i+1] ^ din[i];
    end
endmodule
"""
    elif bug_kind == "left_shift_instead_of_right":
        buggy = f"""
module {name} (
    input [{W-1}:0] din,
    output [{W-1}:0] dout
);
    assign dout = din ^ (din << 1);
endmodule
"""
    else:
        buggy = f"""
module {name} (
    input [{W-1}:0] din,
    output [{W-1}:0] dout
);
    assign dout = {{1'b0, din[{W-1}:1] ^ din[{W-2}:0]}};
endmodule
"""
    tb = f"""
module tb;
    reg [{W-1}:0] din;
    wire [{W-1}:0] dout;
    reg [{W-1}:0] exp_d;
    integer k, j;
    {name} dut(.din(din), .dout(dout));
    initial begin
        for (k = 0; k < (1 << {W}); k = k + 1) begin
            din = k[{W-1}:0]; #1;
            if ({1 if g2b else 0}) begin
                exp_d[{W-1}] = din[{W-1}];
                for (j = {W-2}; j >= 0; j = j - 1) exp_d[j] = exp_d[j+1] ^ din[j];
            end else begin
                exp_d = din ^ (din >> 1);
            end
            if (dout !== exp_d) begin
                $display("FAIL din=%b got=%b exp=%b", din, dout, exp_d);
                $finish;
            end
        end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"comb_{idx:02d}", "combinational", bug_kind,
        f"- Module: `{name}`\n- Ports: `input [{W-1}:0] din`, `output [{W-1}:0] dout`\n"
        f"- Behavior: {W}-bit {'Gray-to-Binary' if g2b else 'Binary-to-Gray'} converter.",
        buggy, gold, tb
    )


# =====================================================================
# CATEGORY 2: SEQUENTIAL & FSM (20 problems)
# =====================================================================

# 21-24: Edge Detectors (rising, falling, dual, rising+en)
for idx, (mode, bug_kind) in enumerate([
    ("rise", "blocking_assignment_race"),
    ("fall", "inverted_edge_polarity"),
    ("dual", "and_instead_of_xor"),
    ("rise_en", "blocking_assignment_with_en"),
], start=1):
    name = f"edge_det_{mode}"
    has_en = (mode == "rise_en")
    en_port = ",\n    input en" if has_en else ""
    cond = {
        "rise": "sig_in & ~prev",
        "fall": "~sig_in & prev",
        "dual": "sig_in ^ prev",
        "rise_en": "en & sig_in & ~prev",
    }[mode]
    gold = f"""
module {name} (
    input clk,
    input rst,
    input sig_in{en_port},
    output reg pulse
);
    reg prev;
    always @(posedge clk) begin
        if (rst) begin
            prev <= 1'b0;
            pulse <= 1'b0;
        end else begin
            pulse <= {cond};
            prev <= {'en ? sig_in : prev' if has_en else 'sig_in'};
        end
    end
endmodule
"""
    if bug_kind == "blocking_assignment_race":
        buggy = f"""
module {name} (
    input clk,
    input rst,
    input sig_in,
    output reg pulse
);
    reg prev;
    always @(posedge clk) begin
        if (rst) begin
            prev = 1'b0;
            pulse = 1'b0;
        end else begin
            prev = sig_in;
            pulse = sig_in & ~prev;
        end
    end
endmodule
"""
    elif bug_kind == "inverted_edge_polarity":
        buggy = gold.replace("~sig_in & prev", "sig_in & ~prev")
    elif bug_kind == "and_instead_of_xor":
        buggy = gold.replace("sig_in ^ prev", "sig_in & prev")
    else:
        buggy = f"""
module {name} (
    input clk,
    input rst,
    input sig_in,
    input en,
    output reg pulse
);
    reg prev;
    always @(posedge clk) begin
        if (rst) begin
            prev = 1'b0;
            pulse = 1'b0;
        end else begin
            prev = en ? sig_in : prev;
            pulse = en & sig_in & ~prev;
        end
    end
endmodule
"""
    tb = f"""
module tb;
    reg clk = 0, rst = 1, sig_in = 0{', en = 1' if has_en else ''};
    wire pulse;
    reg ref_prev = 0, ref_pulse = 0;
    {name} dut(.clk(clk), .rst(rst), .sig_in(sig_in){', .en(en)' if has_en else ''}, .pulse(pulse));
    task step;
        input s;
        input e;
        begin
            sig_in = s; {'en = e;' if has_en else ''}
            #5 clk = 1;
            if (rst) begin ref_pulse = 0; ref_prev = 0; end
            else begin
                ref_pulse = {cond.replace('prev', 'ref_prev').replace('sig_in', 's').replace('en', 'e')};
                ref_prev = {'e ? s : ref_prev' if has_en else 's'};
            end
            #5 clk = 0;
            if (pulse !== ref_pulse) begin
                $display("FAIL s=%b got=%b exp=%b", s, pulse, ref_pulse);
                $finish;
            end
        end
    endtask
    initial begin
        step(0, 1); rst = 0;
        step(0, 1); step(1, 1); step(1, 1); step(0, 1);
        step(1, 0); step(1, 1); step(0, 1); step(1, 1);
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"seq_{idx:02d}", "sequential", bug_kind,
        f"- Module: `{name}`\n- Ports: `input clk, rst, sig_in{', en' if has_en else ''}`, `output reg pulse`\n"
        f"- Behavior: Synchronous active-high reset {mode} edge detector. Registered 1-cycle `pulse` output"
        + (" (samples/updates only when `en == 1`)." if has_en else "."),
        buggy, gold, tb
    )

# 25-28: Mod-N & Saturating Counters
for idx, (N, W, sat, bug_kind) in enumerate([
    (10, 4, False, "off_by_one_wrap_threshold"),
    (12, 4, False, "ignores_enable_on_wrap"),
    (6, 3, False, "wraps_to_one_instead_of_zero"),
    (16, 4, True, "wraps_instead_of_saturating"),
], start=5):
    name = f"cnt_{'sat' if sat else 'mod'}{N}"
    if sat:
        gold = f"""
module {name} (
    input clk,
    input rst,
    input en,
    output reg [{W-1}:0] count,
    output wrap
);
    assign wrap = en && (count == {W}'d{N-1});
    always @(posedge clk) begin
        if (rst)
            count <= {W}'d0;
        else if (en) begin
            if (count == {W}'d{N-1})
                count <= {W}'d{N-1};
            else
                count <= count + 1'b1;
        end
    end
endmodule
"""
    else:
        gold = f"""
module {name} (
    input clk,
    input rst,
    input en,
    output reg [{W-1}:0] count,
    output wrap
);
    assign wrap = en && (count == {W}'d{N-1});
    always @(posedge clk) begin
        if (rst)
            count <= {W}'d0;
        else if (en) begin
            if (count == {W}'d{N-1})
                count <= {W}'d0;
            else
                count <= count + 1'b1;
        end
    end
endmodule
"""
    if bug_kind == "off_by_one_wrap_threshold":
        buggy = gold.replace(f"{W}'d{N-1}", f"{W}'d{N}")
    elif bug_kind == "ignores_enable_on_wrap":
        buggy = gold.replace("assign wrap = en &&", "assign wrap =")
    elif bug_kind == "wraps_to_one_instead_of_zero":
        buggy = gold.replace(f"count <= {W}'d0;\n            else", f"count <= {W}'d1;\n            else")
    else:
        buggy = gold.replace(f"count <= {W}'d{N-1};", f"count <= {W}'d0;")
    tb = f"""
module tb;
    reg clk = 0, rst = 1, en = 0;
    wire [{W-1}:0] count;
    wire wrap;
    integer ref_c = 0, i;
    reg ref_w;
    {name} dut(.clk(clk), .rst(rst), .en(en), .count(count), .wrap(wrap));
    initial begin
        #5 clk = 1; #5 clk = 0; rst = 0;
        for (i = 0; i < 30; i = i + 1) begin
            en = (i % 5 != 3);
            #1;
            ref_w = en && (ref_c == {N-1});
            if (wrap !== ref_w) begin $display("FAIL wrap i=%0d got=%b exp=%b", i, wrap, ref_w); $finish; end
            #4 clk = 1;
            if (en) begin
                if (ref_c == {N-1}) ref_c = {N-1 if sat else 0};
                else ref_c = ref_c + 1;
            end
            #5 clk = 0;
            if (count !== ref_c[{W-1}:0]) begin $display("FAIL cnt i=%0d got=%0d exp=%0d", i, count, ref_c); $finish; end
        end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"seq_{idx:02d}", "sequential", bug_kind,
        f"- Module: `{name}`\n- Ports: `input clk, rst, en`, `output reg [{W-1}:0] count`, `output wrap`\n"
        f"- Behavior: Sync active-high reset {W}-bit {'saturating (max ' + str(N-1) + ')' if sat else 'mod-' + str(N)} counter. `wrap` is high when `en` and `count == {N-1}`.",
        buggy, gold, tb
    )

# 29-32: PISO Shift Registers
for idx, (W, msb_first, bug_kind) in enumerate([
    (4, True, "blocking_shift_collapse"),
    (8, True, "wrong_shift_direction"),
    (4, False, "wrong_shift_direction"),
    (8, False, "wrong_load_shift_priority"),
], start=9):
    name = f"piso_{W}b_{'msb' if msb_first else 'lsb'}"
    out_bit = f"sr[{W-1}]" if msb_first else "sr[0]"
    shift_expr = f"{{sr[{W-2}:0], 1'b0}}" if msb_first else f"{{1'b0, sr[{W-1}:1]}}"
    gold = f"""
module {name} (
    input clk,
    input rst,
    input load,
    input shift_en,
    input [{W-1}:0] din,
    output sout
);
    reg [{W-1}:0] sr;
    assign sout = {out_bit};
    always @(posedge clk) begin
        if (rst)
            sr <= {W}'d0;
        else if (load)
            sr <= din;
        else if (shift_en)
            sr <= {shift_expr};
    end
endmodule
"""
    if bug_kind == "blocking_shift_collapse":
        buggy = f"""
module {name} (
    input clk,
    input rst,
    input load,
    input shift_en,
    input [{W-1}:0] din,
    output sout
);
    reg [{W-1}:0] sr;
    integer i;
    assign sout = sr[{W-1}];
    always @(posedge clk) begin
        if (rst) sr = {W}'d0;
        else if (load) sr = din;
        else if (shift_en) begin
            for (i = 0; i < {W-1}; i = i + 1)
                sr[i+1] = sr[i];
            sr[0] = 1'b0;
        end
    end
endmodule
"""
    elif bug_kind == "wrong_shift_direction":
        wrong_expr = f"{{1'b0, sr[{W-1}:1]}}" if msb_first else f"{{sr[{W-2}:0], 1'b0}}"
        buggy = gold.replace(shift_expr, wrong_expr)
    else:
        buggy = f"""
module {name} (
    input clk,
    input rst,
    input load,
    input shift_en,
    input [{W-1}:0] din,
    output sout
);
    reg [{W-1}:0] sr;
    assign sout = {out_bit};
    always @(posedge clk) begin
        if (rst)
            sr <= {W}'d0;
        else if (shift_en)
            sr <= {shift_expr};
        else if (load)
            sr <= din;
    end
endmodule
"""
    pat = "4'b1011" if W == 4 else "8'b10110101"
    tb = f"""
module tb;
    reg clk = 0, rst = 1, load = 0, shift_en = 0;
    reg [{W-1}:0] din = {pat};
    wire sout;
    reg [{W-1}:0] exp_sr;
    integer i;
    {name} dut(.clk(clk), .rst(rst), .load(load), .shift_en(shift_en), .din(din), .sout(sout));
    initial begin
        #5 clk = 1; #5 clk = 0; rst = 0;
        load = 1; shift_en = 1; #5 clk = 1; #5 clk = 0;
        exp_sr = din; load = 0; shift_en = 1;
        for (i = 0; i < {W}; i = i + 1) begin
            #1;
            if (sout !== {'exp_sr[' + str(W-1) + ']' if msb_first else 'exp_sr[0]'}) begin
                $display("FAIL i=%0d got=%b exp=%b", i, sout, {'exp_sr[' + str(W-1) + ']' if msb_first else 'exp_sr[0]'});
                $finish;
            end
            #4 clk = 1; exp_sr = {'{exp_sr[' + str(W-2) + ':0], 1\'b0}' if msb_first else '{1\'b0, exp_sr[' + str(W-1) + ':1]}'}; #5 clk = 0;
        end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"seq_{idx:02d}", "sequential", bug_kind,
        f"- Module: `{name}`\n- Ports: `input clk, rst, load, shift_en`, `input [{W-1}:0] din`, `output sout`\n"
        f"- Behavior: {W}-bit PISO shift register ({'MSB-first' if msb_first else 'LSB-first'}). `load` has priority over `shift_en`.",
        buggy, gold, tb
    )

# 33-36: Sequence Detector FSMs (Moore)
seq_specs = [
    (13, "seqdet_101_ov", "101", True, "missed_overlap_101"),
    (14, "seqdet_110_ov", "110", True, "missed_self_loop_110"),
    (15, "seqdet_101_no", "101", False, "accidental_overlap_nonov"),
    (16, "seqdet_100_ov", "100", True, "wrong_fallback_100"),
]
for idx, name, pattern, overlap, bug_kind in seq_specs:
    if pattern == "101" and overlap:
        trans_gold = """
            S0: next_state = in_bit ? S1 : S0;
            S1: next_state = in_bit ? S1 : S2;
            S2: next_state = in_bit ? S3 : S0;
            S3: next_state = in_bit ? S1 : S2;
"""
        trans_bug = trans_gold.replace("S3: next_state = in_bit ? S1 : S2;", "S3: next_state = in_bit ? S1 : S0;")
        vec = "10'b1010110101"
    elif pattern == "110" and overlap:
        trans_gold = """
            S0: next_state = in_bit ? S1 : S0;
            S1: next_state = in_bit ? S2 : S0;
            S2: next_state = in_bit ? S2 : S3;
            S3: next_state = in_bit ? S1 : S0;
"""
        trans_bug = trans_gold.replace("S2: next_state = in_bit ? S2 : S3;", "S2: next_state = in_bit ? S0 : S3;")
        vec = "10'b1110110110"
    elif pattern == "101" and not overlap:
        trans_gold = """
            S0: next_state = in_bit ? S1 : S0;
            S1: next_state = in_bit ? S1 : S2;
            S2: next_state = in_bit ? S3 : S0;
            S3: next_state = in_bit ? S1 : S0;
"""
        trans_bug = trans_gold.replace("S3: next_state = in_bit ? S1 : S0;", "S3: next_state = in_bit ? S1 : S2;")
        vec = "10'b1010101101"
    else:
        trans_gold = """
            S0: next_state = in_bit ? S1 : S0;
            S1: next_state = in_bit ? S1 : S2;
            S2: next_state = in_bit ? S1 : S3;
            S3: next_state = in_bit ? S1 : S0;
"""
        trans_bug = trans_gold.replace("S2: next_state = in_bit ? S1 : S3;", "S2: next_state = in_bit ? S0 : S3;")
        vec = "10'b1010010010"

    def make_fsm(trans):
        return f"""
module {name} (
    input clk,
    input rst,
    input in_bit,
    output detected
);
    localparam S0 = 2'd0, S1 = 2'd1, S2 = 2'd2, S3 = 2'd3;
    reg [1:0] state, next_state;
    assign detected = (state == S3);
    always @(posedge clk) begin
        if (rst) state <= S0;
        else state <= next_state;
    end
    always @(*) begin
        next_state = S0;
        case (state)
{trans.rstrip()}
            default: next_state = S0;
        endcase
    end
endmodule
"""
    gold = make_fsm(trans_gold)
    buggy = make_fsm(trans_bug)
    # Precompute expected detection bits for the 10-bit MSB-first stream
    bits = [int(c) for c in vec.split("'b")[1]]
    st = 0
    exp_bits = []
    for b in bits:
        if pattern == "101" and overlap:
            st = {0: (0, 1), 1: (2, 1), 2: (0, 3), 3: (2, 1)}[st][b]
        elif pattern == "110":
            st = {0: (0, 1), 1: (0, 2), 2: (3, 2), 3: (0, 1)}[st][b]
        elif pattern == "101" and not overlap:
            st = {0: (0, 1), 1: (2, 1), 2: (0, 3), 3: (0, 1)}[st][b]
        else:
            st = {0: (0, 1), 1: (2, 1), 2: (3, 1), 3: (0, 1)}[st][b]
        exp_bits.append(1 if st == 3 else 0)
    exp_str = "10'b" + "".join(str(x) for x in exp_bits)
    tb = f"""
module tb;
    reg clk = 0, rst = 1, in_bit = 0;
    wire detected;
    reg [9:0] stream = {vec};
    reg [9:0] exp_det = {exp_str};
    integer i;
    {name} dut(.clk(clk), .rst(rst), .in_bit(in_bit), .detected(detected));
    initial begin
        #5 clk = 1; #5 clk = 0; rst = 0;
        for (i = 9; i >= 0; i = i - 1) begin
            in_bit = stream[i];
            #5 clk = 1; #5 clk = 0;
            if (detected !== exp_det[i]) begin
                $display("FAIL idx=%0d got=%b exp=%b", i, detected, exp_det[i]);
                $finish;
            end
        end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"seq_{idx:02d}", "sequential", bug_kind,
        f"- Module: `{name}`\n- Ports: `input clk, rst, in_bit`, `output detected`\n"
        f"- Behavior: Moore FSM detecting `{pattern}` ({'overlapping' if overlap else 'non-overlapping'}) on `in_bit` with active-high sync reset.",
        buggy, gold, tb
    )

# 37-40: LFSRs (4, 5, 6, 8 bit)
for idx, (W, tap_expr, bug_kind) in enumerate([
    (4, "q[3] ^ q[2]", "zero_seed_lockup"),
    (5, "q[4] ^ q[2]", "wrong_feedback_tap"),
    (6, "q[5] ^ q[4]", "ignores_enable"),
    (8, "q[7] ^ q[5] ^ q[4] ^ q[3]", "and_instead_of_xor_tap"),
], start=17):
    name = f"lfsr_{W}b"
    gold = f"""
module {name} (
    input clk,
    input rst,
    input en,
    output reg [{W-1}:0] q
);
    wire fb = {tap_expr};
    always @(posedge clk) begin
        if (rst)
            q <= {{{W}{{1'b1}}}};
        else if (en)
            q <= {{q[{W-2}:0], fb}};
    end
endmodule
"""
    if bug_kind == "zero_seed_lockup":
        buggy = gold.replace(f"{{{W}{{1'b1}}}}", f"{W}'d0")
    elif bug_kind == "wrong_feedback_tap":
        buggy = gold.replace(tap_expr, "q[4] ^ q[0]")
    elif bug_kind == "ignores_enable":
        buggy = gold.replace("else if (en)", "else")
    else:
        buggy = gold.replace("^", "&")
    tb = f"""
module tb;
    reg clk = 0, rst = 1, en = 0;
    wire [{W-1}:0] q;
    reg [{W-1}:0] ref_q;
    integer i;
    {name} dut(.clk(clk), .rst(rst), .en(en), .q(q));
    initial begin
        #5 clk = 1; #5 clk = 0; rst = 0;
        ref_q = {{{W}{{1'b1}}}};
        for (i = 0; i < 16; i = i + 1) begin
            en = (i != 4 && i != 9);
            #5 clk = 1;
            if (en) ref_q = {{ref_q[{W-2}:0], {tap_expr.replace('q[', 'ref_q[')}}};
            #5 clk = 0;
            if (q !== ref_q) begin
                $display("FAIL i=%0d got=%b exp=%b", i, q, ref_q);
                $finish;
            end
        end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"seq_{idx:02d}", "sequential", bug_kind,
        f"- Module: `{name}`\n- Ports: `input clk, rst, en`, `output reg [{W-1}:0] q`\n"
        f"- Behavior: {W}-bit Fibonacci LFSR shifting left with feedback `{tap_expr}`. Sync active-high reset sets `q` to all 1s; shifts only when `en == 1`.",
        buggy, gold, tb
    )


# =====================================================================
# CATEGORY 3: SUBSYSTEMS & PROTOCOLS (20 problems)
# =====================================================================

# 41-44: Synchronous FWFT FIFO
for idx, (D, AW, W, bug_kind) in enumerate([
    (4, 2, 8, "full_condition_equals_empty"),
    (8, 3, 8, "overflow_write_when_full"),
    (4, 2, 16, "underflow_read_when_empty"),
    (8, 3, 16, "missing_msb_wrap_check"),
], start=1):
    name = f"sync_fifo_d{D}_w{W}"
    gold = f"""
module {name} (
    input clk,
    input rst,
    input wr_en,
    input rd_en,
    input [{W-1}:0] din,
    output [{W-1}:0] dout,
    output full,
    output empty
);
    reg [{W-1}:0] mem [0:{D-1}];
    reg [{AW}:0] wr_ptr, rd_ptr;
    assign empty = (wr_ptr == rd_ptr);
    assign full  = (wr_ptr[{AW}] != rd_ptr[{AW}]) && (wr_ptr[{AW-1}:0] == rd_ptr[{AW-1}:0]);
    assign dout  = mem[rd_ptr[{AW-1}:0]];
    always @(posedge clk) begin
        if (rst) begin
            wr_ptr <= {AW+1}'d0;
            rd_ptr <= {AW+1}'d0;
        end else begin
            if (wr_en && !full) begin
                mem[wr_ptr[{AW-1}:0]] <= din;
                wr_ptr <= wr_ptr + 1'b1;
            end
            if (rd_en && !empty) begin
                rd_ptr <= rd_ptr + 1'b1;
            end
        end
    end
endmodule
"""
    if bug_kind == "full_condition_equals_empty":
        buggy = gold.replace(f"(wr_ptr[{AW}] != rd_ptr[{AW}]) && (wr_ptr[{AW-1}:0] == rd_ptr[{AW-1}:0])", "(wr_ptr == rd_ptr)")
    elif bug_kind == "overflow_write_when_full":
        buggy = gold.replace("if (wr_en && !full)", "if (wr_en)")
    elif bug_kind == "underflow_read_when_empty":
        buggy = gold.replace("if (rd_en && !empty)", "if (rd_en)")
    else:
        buggy = gold.replace(f"(wr_ptr[{AW}] != rd_ptr[{AW}]) && ", "")
    tb = f"""
module tb;
    reg clk = 0, rst = 1, wr_en = 0, rd_en = 0;
    reg [{W-1}:0] din = 0;
    wire [{W-1}:0] dout;
    wire full, empty;
    integer i;
    {name} dut(.clk(clk), .rst(rst), .wr_en(wr_en), .rd_en(rd_en), .din(din), .dout(dout), .full(full), .empty(empty));
    task tick; begin #5 clk = 1; #5 clk = 0; end endtask
    initial begin
        tick; rst = 0;
        if (!empty || full) begin $display("FAIL init"); $finish; end
        // Read while empty must not corrupt
        rd_en = 1; tick; rd_en = 0;
        if (!empty) begin $display("FAIL underflow"); $finish; end
        // Fill to full
        for (i = 0; i < {D}; i = i + 1) begin
            wr_en = 1; din = i[{W-1}:0] + {W}'d10; tick;
        end
        wr_en = 0;
        if (!full || empty) begin $display("FAIL full"); $finish; end
        // Write while full must not overwrite entry 0
        wr_en = 1; din = {W}'d99; tick; wr_en = 0;
        // Drain and verify order
        for (i = 0; i < {D}; i = i + 1) begin
            if (dout !== (i[{W-1}:0] + {W}'d10)) begin
                $display("FAIL dout i=%0d got=%0d exp=%0d", i, dout, i + 10); $finish;
            end
            rd_en = 1; tick; rd_en = 0;
        end
        if (!empty || full) begin $display("FAIL empty_end"); $finish; end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"proto_{idx:02d}", "protocol", bug_kind,
        f"- Module: `{name}`\n- Ports: `input clk, rst, wr_en, rd_en`, `input [{W-1}:0] din`, `output [{W-1}:0] dout`, `output full, empty`\n"
        f"- Behavior: Depth-{D}, {W}-bit synchronous FWFT FIFO (`dout = mem[rd_ptr]`). Ignore writes when `full` and reads when `empty`.",
        buggy, gold, tb
    )

# 45-48: Fixed-Priority Arbiters
for idx, (W, lsb_first, bug_kind) in enumerate([
    (4, True, "multi_grant_missing_else"),
    (4, False, "inverted_arbiter_priority"),
    (8, True, "missing_default_zero_grant"),
    (8, False, "inverted_arbiter_priority"),
], start=5):
    name = f"arb_{W}w_{'lsb' if lsb_first else 'msb'}"
    order = list(range(W)) if lsb_first else list(range(W - 1, -1, -1))
    chain = "\n        ".join(
        f"{'if' if k == 0 else 'else if'} (req[{i}]) gnt[{i}] = 1'b1;"
        for k, i in enumerate(order)
    )
    gold = f"""
module {name} (
    input [{W-1}:0] req,
    output reg [{W-1}:0] gnt
);
    always @(*) begin
        gnt = {W}'d0;
        {chain}
    end
endmodule
"""
    if bug_kind == "multi_grant_missing_else":
        buggy = gold.replace("else if", "if")
    elif bug_kind == "inverted_arbiter_priority":
        inv_chain = "\n        ".join(
            f"{'if' if k == 0 else 'else if'} (req[{i}]) gnt[{i}] = 1'b1;"
            for k, i in enumerate(reversed(order))
        )
        buggy = f"""
module {name} (
    input [{W-1}:0] req,
    output reg [{W-1}:0] gnt
);
    always @(*) begin
        gnt = {W}'d0;
        {inv_chain}
    end
endmodule
"""
    else:
        buggy = gold.replace(f"gnt = {W}'d0;\n        ", "")
    tb = f"""
module tb;
    reg [{W-1}:0] req;
    wire [{W-1}:0] gnt;
    reg [{W-1}:0] exp_g;
    integer k, b, found;
    {name} dut(.req(req), .gnt(gnt));
    initial begin
        for (k = 0; k < (1 << {W}); k = k + 1) begin
            req = k[{W-1}:0]; #1;
            exp_g = {W}'d0; found = 0;
            for (b = {'0; b < ' + str(W) + '; b = b + 1' if lsb_first else str(W-1) + '; b >= 0; b = b - 1'}) begin
                if (!found && req[b]) begin exp_g[b] = 1'b1; found = 1; end
            end
            if (gnt !== exp_g) begin
                $display("FAIL req=%b got=%b exp=%b", req, gnt, exp_g);
                $finish;
            end
        end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"proto_{idx:02d}", "protocol", bug_kind,
        f"- Module: `{name}`\n- Ports: `input [{W-1}:0] req`, `output reg [{W-1}:0] gnt`\n"
        f"- Behavior: Combinational {W}-way fixed-priority arbiter ({'LSB' if lsb_first else 'MSB'} highest priority). One-hot grant, or 0 when `req == 0`.",
        buggy, gold, tb
    )

# 49-52: Valid/Ready Pipeline Stage (AXI-Stream style)
for idx, (W, bug_kind) in enumerate([
    (8, "overwrites_stalled_beat"),
    (16, "never_clears_valid_on_drain"),
    (32, "s_ready_hardwired_high"),
    (8, "drops_bubble_collapse"),
], start=9):
    name = f"vr_pipe_{W}b_{idx}"
    gold = f"""
module {name} (
    input clk,
    input rst,
    input s_valid,
    output s_ready,
    input [{W-1}:0] s_data,
    output reg m_valid,
    input m_ready,
    output reg [{W-1}:0] m_data
);
    assign s_ready = ~m_valid | m_ready;
    always @(posedge clk) begin
        if (rst) begin
            m_valid <= 1'b0;
            m_data  <= {W}'d0;
        end else if (s_ready) begin
            m_valid <= s_valid;
            if (s_valid) m_data <= s_data;
        end
    end
endmodule
"""
    if bug_kind == "overwrites_stalled_beat":
        buggy = gold.replace("else if (s_ready)", "else if (s_valid)")
    elif bug_kind == "never_clears_valid_on_drain":
        buggy = gold.replace("m_valid <= s_valid;", "if (s_valid) m_valid <= 1'b1;")
    elif bug_kind == "s_ready_hardwired_high":
        buggy = gold.replace("assign s_ready = ~m_valid | m_ready;", "assign s_ready = 1'b1;")
    else:
        buggy = gold.replace("assign s_ready = ~m_valid | m_ready;", "assign s_ready = m_ready;")
    tb = f"""
module tb;
    reg clk = 0, rst = 1, s_valid = 0, m_ready = 0;
    reg [{W-1}:0] s_data = 0;
    wire s_ready, m_valid;
    wire [{W-1}:0] m_data;
    {name} dut(.clk(clk), .rst(rst), .s_valid(s_valid), .s_ready(s_ready), .s_data(s_data), .m_valid(m_valid), .m_ready(m_ready), .m_data(m_data));
    task tick; begin #5 clk = 1; #5 clk = 0; end endtask
    initial begin
        tick; rst = 0;
        // Empty stage must accept even when m_ready=0 (bubble collapse)
        m_ready = 0; s_valid = 1; s_data = {W}'d42; #1;
        if (!s_ready) begin $display("FAIL bubble_collapse"); $finish; end
        tick;
        if (!m_valid || m_data !== {W}'d42) begin $display("FAIL capture"); $finish; end
        // Backpressure: m_ready=0, s_valid=1 with new data must NOT overwrite 42 and s_ready must be 0
        s_data = {W}'d99; #1;
        if (s_ready) begin $display("FAIL backpressure_ready"); $finish; end
        tick;
        if (!m_valid || m_data !== {W}'d42) begin $display("FAIL stall_overwrite"); $finish; end
        // Drain without new input: m_valid must clear
        m_ready = 1; s_valid = 0; tick;
        if (m_valid) begin $display("FAIL drain_clear"); $finish; end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"proto_{idx:02d}", "protocol", bug_kind,
        f"- Module: `{name}`\n- Ports: `input clk, rst, s_valid, m_ready`, `input [{W-1}:0] s_data`, `output s_ready`, `output reg m_valid`, `output reg [{W-1}:0] m_data`\n"
        f"- Behavior: 1-stage valid/ready pipeline register with bubble collapse (`s_ready = ~m_valid | m_ready`). Holds `m_data` during backpressure and clears `m_valid` when drained.",
        buggy, gold, tb
    )

# 53-56: APB3 Slave Register Interface
for idx, (W, use_strb, bug_kind) in enumerate([
    (8, False, "writes_in_setup_phase"),
    (16, False, "wrong_reset_polarity"),
    (32, False, "writes_during_read"),
    (32, True, "ignores_pstrb_byte_enables"),
], start=13):
    name = f"apb_reg_{W}b_{idx}"
    strb_port = ",\n    input [3:0] pstrb" if use_strb else ""
    wr_body = (
        "if (pstrb[0]) reg_val[7:0]   <= pwdata[7:0];\n"
        "            if (pstrb[1]) reg_val[15:8]  <= pwdata[15:8];\n"
        "            if (pstrb[2]) reg_val[23:16] <= pwdata[23:16];\n"
        "            if (pstrb[3]) reg_val[31:24] <= pwdata[31:24];"
        if use_strb else "reg_val <= pwdata;"
    )
    gold = f"""
module {name} (
    input pclk,
    input presetn,
    input psel,
    input penable,
    input pwrite{strb_port},
    input [{W-1}:0] pwdata,
    output [{W-1}:0] prdata,
    output pready
);
    reg [{W-1}:0] reg_val;
    assign pready = 1'b1;
    assign prdata = reg_val;
    always @(posedge pclk or negedge presetn) begin
        if (!presetn)
            reg_val <= {W}'d0;
        else if (psel && penable && pwrite) begin
            {wr_body}
        end
    end
endmodule
"""
    if bug_kind == "writes_in_setup_phase":
        buggy = gold.replace("psel && penable && pwrite", "psel && pwrite")
    elif bug_kind == "wrong_reset_polarity":
        buggy = gold.replace("negedge presetn", "posedge presetn").replace("if (!presetn)", "if (presetn)")
    elif bug_kind == "writes_during_read":
        buggy = gold.replace("psel && penable && pwrite", "psel && penable")
    else:
        buggy = gold.replace(wr_body, "reg_val <= pwdata;")
    tb = f"""
module tb;
    reg pclk = 0, presetn = 0, psel = 0, penable = 0, pwrite = 0;
    {'reg [3:0] pstrb = 4\'b1111;' if use_strb else ''}
    reg [{W-1}:0] pwdata = 0;
    wire [{W-1}:0] prdata;
    wire pready;
    {name} dut(.pclk(pclk), .presetn(presetn), .psel(psel), .penable(penable), .pwrite(pwrite){', .pstrb(pstrb)' if use_strb else ''}, .pwdata(pwdata), .prdata(prdata), .pready(pready));
    task tick; begin #5 pclk = 1; #5 pclk = 0; end endtask
    initial begin
        #1; if (prdata !== {W}'d0 || pready !== 1'b1) begin $display("FAIL rst"); $finish; end
        presetn = 1;
        // Setup phase must NOT write
        psel = 1; penable = 0; pwrite = 1; pwdata = {W}'h{'A5' if W==8 else ('1234' if W==16 else '11223344')}; tick;
        if (prdata !== {W}'d0) begin $display("FAIL setup_write"); $finish; end
        // Access phase writes
        penable = 1; tick;
        if (prdata !== {W}'h{'A5' if W==8 else ('1234' if W==16 else '11223344')}) begin $display("FAIL access_write"); $finish; end
        // Read phase must NOT overwrite
        pwrite = 0; pwdata = {W}'h{'5A' if W==8 else ('FFFF' if W==16 else 'DEADBEEF')}; tick;
        if (prdata !== {W}'h{'A5' if W==8 else ('1234' if W==16 else '11223344')}) begin $display("FAIL read_corrupt"); $finish; end
        {'pwrite = 1; pstrb = 4\'b0101; pwdata = 32\'hAABBCCDD; tick; if (prdata !== 32\'h11BB33DD) begin $display("FAIL pstrb got=%h", prdata); $finish; end' if use_strb else ''}
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"proto_{idx:02d}", "protocol", bug_kind,
        f"- Module: `{name}`\n- Ports: `input pclk, presetn, psel, penable, pwrite{', [3:0] pstrb' if use_strb else ''}`, `input [{W-1}:0] pwdata`, `output [{W-1}:0] prdata`, `output pready`\n"
        f"- Behavior: APB3 slave register with active-low async reset `presetn`. Writes only when `psel && penable && pwrite`{' using byte enables `pstrb`' if use_strb else ''}; `pready = 1`.",
        buggy, gold, tb
    )

# 57-60: Credit-Based Flow Controller
for idx, (MAX_C, W, bug_kind) in enumerate([
    (4, 3, "credit_underflow_at_zero"),
    (8, 4, "drops_return_on_simultaneous_grant"),
    (16, 5, "grants_when_credits_zero"),
    (8, 4, "resets_credits_to_zero_deadlock"),
], start=17):
    name = f"credit_ctrl_m{MAX_C}_{idx}"
    gold = f"""
module {name} (
    input clk,
    input rst,
    input send_req,
    input ret_credit,
    output grant,
    output reg [{W-1}:0] credits
);
    assign grant = send_req && (credits > {W}'d0);
    always @(posedge clk) begin
        if (rst) begin
            credits <= {W}'d{MAX_C};
        end else begin
            case ({{grant, ret_credit}})
                2'b10: credits <= credits - 1'b1;
                2'b01: if (credits < {W}'d{MAX_C}) credits <= credits + 1'b1;
                default: credits <= credits;
            endcase
        end
    end
endmodule
"""
    if bug_kind == "credit_underflow_at_zero":
        buggy = f"""
module {name} (
    input clk,
    input rst,
    input send_req,
    input ret_credit,
    output grant,
    output reg [{W-1}:0] credits
);
    assign grant = send_req && (credits > {W}'d0);
    always @(posedge clk) begin
        if (rst) credits <= {W}'d{MAX_C};
        else if (send_req && !ret_credit) credits <= credits - 1'b1;
        else if (!send_req && ret_credit && credits < {W}'d{MAX_C}) credits <= credits + 1'b1;
    end
endmodule
"""
    elif bug_kind == "drops_return_on_simultaneous_grant":
        buggy = f"""
module {name} (
    input clk,
    input rst,
    input send_req,
    input ret_credit,
    output grant,
    output reg [{W-1}:0] credits
);
    assign grant = send_req && (credits > {W}'d0);
    always @(posedge clk) begin
        if (rst) credits <= {W}'d{MAX_C};
        else if (grant) credits <= credits - 1'b1;
        else if (ret_credit && credits < {W}'d{MAX_C}) credits <= credits + 1'b1;
    end
endmodule
"""
    elif bug_kind == "grants_when_credits_zero":
        buggy = gold.replace(f"send_req && (credits > {W}'d0)", "send_req")
    else:
        buggy = gold.replace(f"credits <= {W}'d{MAX_C};", f"credits <= {W}'d0;")
    tb = f"""
module tb;
    reg clk = 0, rst = 1, send_req = 0, ret_credit = 0;
    wire grant;
    wire [{W-1}:0] credits;
    integer i;
    {name} dut(.clk(clk), .rst(rst), .send_req(send_req), .ret_credit(ret_credit), .grant(grant), .credits(credits));
    task tick; begin #5 clk = 1; #5 clk = 0; end endtask
    initial begin
        tick; rst = 0;
        if (credits !== {W}'d{MAX_C}) begin $display("FAIL init got=%0d", credits); $finish; end
        // Simultaneous send + return keeps credits unchanged
        send_req = 1; ret_credit = 1; #1;
        if (!grant) begin $display("FAIL sim_grant"); $finish; end
        tick;
        if (credits !== {W}'d{MAX_C}) begin $display("FAIL sim_credits got=%0d", credits); $finish; end
        // Drain all credits
        ret_credit = 0;
        for (i = 0; i < {MAX_C}; i = i + 1) begin
            #1; if (!grant) begin $display("FAIL drain_grant i=%0d", i); $finish; end
            tick;
        end
        if (credits !== {W}'d0) begin $display("FAIL zero got=%0d", credits); $finish; end
        // At 0 credits: no grant and no underflow
        #1; if (grant) begin $display("FAIL zero_grant"); $finish; end
        tick;
        if (credits !== {W}'d0) begin $display("FAIL underflow got=%0d", credits); $finish; end
        $display("PASS_ALL");
        $finish;
    end
endmodule
"""
    add_problem(
        f"proto_{idx:02d}", "protocol", bug_kind,
        f"- Module: `{name}`\n- Ports: `input clk, rst, send_req, ret_credit`, `output grant`, `output reg [{W-1}:0] credits`\n"
        f"- Behavior: Credit flow controller resetting `credits` to {MAX_C}. `grant = send_req && (credits > 0)`. Handles simultaneous grant + return without losing credits and saturates at [0, {MAX_C}].",
        buggy, gold, tb
    )


def verify_and_write(out_path="benchmark_60.jsonl"):
    assert len(PROBLEMS) == 60, f"Expected 60 problems, got {len(PROBLEMS)}"
    gold_ok = 0
    buggy_failed = 0
    for p in PROBLEMS:
        with tempfile.TemporaryDirectory() as td:
            g_v = os.path.join(td, "gold.v")
            b_v = os.path.join(td, "buggy.v")
            tb_v = os.path.join(td, "tb.v")
            out_g = os.path.join(td, "g.vvp")
            out_b = os.path.join(td, "b.vvp")
            open(g_v, "w", encoding="utf-8").write(p["gold_rtl"] + "\n")
            open(b_v, "w", encoding="utf-8").write(p["buggy_rtl"] + "\n")
            open(tb_v, "w", encoding="utf-8").write(p["testbench"] + "\n")

            # Gold: must pass -Wall with 0 warnings AND PASS_ALL
            lg = subprocess.run(["iverilog", "-Wall", "-g2001", "-o", out_g, g_v], capture_output=True, text=True)
            assert lg.returncode == 0 and lg.stderr.strip() == "", f"Gold lint failed on {p['id']}: {lg.stderr}"
            cg = subprocess.run(["iverilog", "-g2001", "-o", out_g, g_v, tb_v], capture_output=True, text=True)
            assert cg.returncode == 0, f"Gold TB compile failed on {p['id']}: {cg.stderr}"
            rg = subprocess.run(["vvp", out_g], capture_output=True, text=True, timeout=5)
            assert "PASS_ALL" in rg.stdout and "FAIL" not in rg.stdout, f"Gold sim failed on {p['id']}: {rg.stdout}"
            gold_ok += 1

            # Buggy: must fail simulation OR fail compile
            cb = subprocess.run(["iverilog", "-g2001", "-o", out_b, b_v, tb_v], capture_output=True, text=True)
            if cb.returncode != 0:
                buggy_failed += 1
            else:
                rb = subprocess.run(["vvp", out_b], capture_output=True, text=True, timeout=5)
                assert "PASS_ALL" not in rb.stdout or "FAIL" in rb.stdout, f"Buggy unexpectedly passed on {p['id']}!"
                buggy_failed += 1

    with open(out_path, "w", encoding="utf-8") as f:
        for p in PROBLEMS:
            f.write(json.dumps(p) + "\n")
    print(f"VERIFIED 60/60 | Gold clean+pass: {gold_ok}/60 | Buggy caught: {buggy_failed}/60 -> {out_path}")


if __name__ == "__main__":
    verify_and_write()