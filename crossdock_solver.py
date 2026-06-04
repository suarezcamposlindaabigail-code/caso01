"""
crossdock_solver.py
Cross-Docking MIP Solver — LogiFast CR
Universidad de Costa Rica — IE — I Sem 2026

Solves the cross-docking sequencing problem using PuLP (CBC/GLPK/HiGHS).
Accepts any TS5-format file.
"""

import re
import time
import pulp
import pandas as pd
from pathlib import Path


# ── DATA PARSER ──────────────────────────────────────────────────────────────

def parse_ts5(filepath: str) -> dict:
    """
    Parse a TS5-format file.
    Format:  i <n>  o <n>  n <n>  r <i> <k> <qty>  s <j> <k> <qty>
    Returns dict with keys: I, J, K, r, s
    """
    text = Path(filepath).read_text()
    tokens = text.split()

    i_count = o_count = n_count = None
    r = {}   # r[i][k]
    s = {}   # s[j][k]

    idx = 0
    while idx < len(tokens):
        t = tokens[idx]
        if t == 'i':
            i_count = int(tokens[idx + 1]); idx += 2
        elif t == 'o':
            o_count = int(tokens[idx + 1]); idx += 2
        elif t == 'n':
            n_count = int(tokens[idx + 1]); idx += 2
        elif t == 'r':
            truck = int(tokens[idx + 1])
            prod  = int(tokens[idx + 2])
            qty   = int(tokens[idx + 3])
            r.setdefault(truck, {})[prod] = qty
            idx += 4
        elif t == 's':
            truck = int(tokens[idx + 1])
            prod  = int(tokens[idx + 2])
            qty   = int(tokens[idx + 3])
            s.setdefault(truck, {})[prod] = qty
            idx += 4
        else:
            idx += 1

    I = list(range(1, i_count + 1))
    J = list(range(1, o_count + 1))
    K = list(range(1, n_count + 1))

    # Fill zeros for missing (truck, product) combinations
    r_full = {i: {k: r.get(i, {}).get(k, 0) for k in K} for i in I}
    s_full = {j: {k: s.get(j, {}).get(k, 0) for k in K} for j in J}

    return {"I": I, "J": J, "K": K, "r": r_full, "s": s_full}


# ── MIP MODEL ────────────────────────────────────────────────────────────────

def build_and_solve(data: dict, time_limit: int = 300, mip_gap: float = 0.01):
    """
    Build the MIP model and solve it.
    Returns a results dict.
    """
    I, J, K = data["I"], data["J"], data["K"]
    r, s     = data["r"], data["s"]

    # Operational parameters
    T_UNIT   = 1    # min per unit
    T_TRANS  = 5    # min per internal transfer
    T_CHANGE = 10   # min changeover
    M        = 100_000

    prob = pulp.LpProblem("CrossDock_MIP", pulp.LpMinimize)

    # ── VARIABLES ─────────────────────────────────────────────────────────────

    # Continuous
    x = {(i, j, k): pulp.LpVariable(f"x_{i}_{j}_{k}", lowBound=0)
         for i in I for j in J for k in K}

    A = {i: pulp.LpVariable(f"A_{i}", lowBound=0) for i in I}
    D = {j: pulp.LpVariable(f"D_{j}", lowBound=0) for j in J}
    C  = pulp.LpVariable("C", lowBound=0)

    # Binary
    u = {(i, i2): pulp.LpVariable(f"u_{i}_{i2}", cat="Binary")
         for i in I for i2 in I if i != i2}
    v = {(j, j2): pulp.LpVariable(f"v_{j}_{j2}", cat="Binary")
         for j in J for j2 in J if j != j2}
    w = {(i, j): pulp.LpVariable(f"w_{i}_{j}", cat="Binary")
         for i in I for j in J}

    # ── OBJECTIVE ─────────────────────────────────────────────────────────────
    prob += C, "Minimize_Makespan"

    # ── CONSTRAINTS ───────────────────────────────────────────────────────────

    # (1) Makespan >= departure of every outbound truck
    for j in J:
        prob += C >= D[j], f"makespan_j{j}"

    # (2) Flow conservation: all units from inbound truck i must leave
    for i in I:
        for k in K:
            prob += pulp.lpSum(x[i, j, k] for j in J) == r[i][k], \
                   f"flow_out_i{i}_k{k}"

    # (3) Flow conservation: meet outbound truck j demand
    for j in J:
        for k in K:
            prob += pulp.lpSum(x[i, j, k] for i in I) == s[j][k], \
                   f"flow_in_j{j}_k{k}"

    # (4) Link x[i,j,k] → w[i,j]
    for i in I:
        for j in J:
            for k in K:
                prob += x[i, j, k] <= M * w[i, j], \
                       f"link_x_w_i{i}_j{j}_k{k}"

    # (5) Inbound sequence: antisymmetry
    for i in I:
        for i2 in I:
            if i < i2:
                prob += u[i, i2] + u[i2, i] == 1, f"seq_in_antisym_{i}_{i2}"

    # (6) Inbound ordering: arrival times respect sequence
    unload = {i: T_UNIT * sum(r[i][k] for k in K) for i in I}
    for i in I:
        for i2 in I:
            if i != i2:
                prob += A[i2] >= A[i] + unload[i] + T_CHANGE \
                               - M * (1 - u[i, i2]), \
                       f"seq_in_order_{i}_{i2}"

    # (7) Outbound sequence: antisymmetry
    for j in J:
        for j2 in J:
            if j < j2:
                prob += v[j, j2] + v[j2, j] == 1, f"seq_out_antisym_{j}_{j2}"

    # (8) Outbound ordering: departure times respect sequence
    load = {j: T_UNIT * sum(s[j][k] for k in K) for j in J}
    for j in J:
        for j2 in J:
            if j != j2:
                prob += D[j2] >= D[j] + load[j] + T_CHANGE \
                               - M * (1 - v[j, j2]), \
                       f"seq_out_order_{j}_{j2}"

    # (13) Departure of outbound truck >= arrival of inbound truck + handling,
    #      when products flow between them
    for i in I:
        for j in J:
            prob += D[j] >= A[i] + unload[i] + T_TRANS + load[j] \
                           - M * (1 - w[i, j]), \
                   f"link_dep_arr_i{i}_j{j}"

    # ── SOLVE ─────────────────────────────────────────────────────────────────
    solver = pulp.HiGHS_CMD(
        timeLimit=time_limit,
        gapRel=mip_gap,
        msg=True,
        options=[]
    )

    t0 = time.time()
    status = prob.solve(solver)
    elapsed = time.time() - t0

    if pulp.LpStatus[status] not in ("Optimal", "Not Solved"):
        # fallback to CBC if HiGHS not installed
        try:
            solver = pulp.PULP_CBC_CMD(timeLimit=time_limit, gapRel=mip_gap, msg=True)
            t0 = time.time()
            status = prob.solve(solver)
            elapsed = time.time() - t0
        except Exception:
            pass

    # ── EXTRACT RESULTS ───────────────────────────────────────────────────────
    makespan_val = pulp.value(C) if pulp.value(C) is not None else None

    arrival_times  = {i: pulp.value(A[i]) for i in I}
    departure_times = {j: pulp.value(D[j]) for j in J}

    # Inbound sequence (sort by arrival time)
    inbound_seq = sorted(I, key=lambda i: arrival_times[i] or 0)

    # Outbound sequence (sort by departure time)
    outbound_seq = sorted(J, key=lambda j: departure_times[j] or 0)

    # Flow matrix (x[i,j,k] > 0)
    flows = []
    for i in I:
        for j in J:
            for k in K:
                val = pulp.value(x[i, j, k])
                if val and val > 0.5:
                    flows.append({"inbound": i, "outbound": j, "product": k, "units": val})

    return {
        "status": pulp.LpStatus[status],
        "makespan": makespan_val,
        "arrival_times": arrival_times,
        "departure_times": departure_times,
        "inbound_sequence": inbound_seq,
        "outbound_sequence": outbound_seq,
        "flows": flows,
        "solve_time_s": round(elapsed, 2),
    }


# ── PRETTY PRINT ─────────────────────────────────────────────────────────────

def print_results(res: dict, data: dict):
    print("\n" + "=" * 60)
    print(f"  STATUS   : {res['status']}")
    print(f"  MAKESPAN : {res['makespan']:.1f} minutes")
    print(f"  SOLVE TIME: {res['solve_time_s']} s")
    print("=" * 60)

    print("\n▸ INBOUND TRUCK SEQUENCE (order of service):")
    for rank, i in enumerate(res["inbound_sequence"], 1):
        print(f"   {rank}. Truck R{i}  |  starts at {res['arrival_times'][i]:.1f} min")

    print("\n▸ OUTBOUND TRUCK SEQUENCE (order of service):")
    for rank, j in enumerate(res["outbound_sequence"], 1):
        print(f"   {rank}. Truck S{j}  |  departs at {res['departure_times'][j]:.1f} min")

    if res["flows"]:
        print("\n▸ PRODUCT FLOWS (non-zero):")
        df = pd.DataFrame(res["flows"])
        print(df.to_string(index=False))
    print()


# ── MAIN ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    ts5_file = sys.argv[1] if len(sys.argv) > 1 else "data/TS5.txt"
    print(f"Parsing: {ts5_file}")
    data = parse_ts5(ts5_file)

    print(f"  Inbound trucks : {data['I']}")
    print(f"  Outbound trucks: {data['J']}")
    print(f"  Products       : {data['K']}")

    res = build_and_solve(data)
    print_results(res, data)
