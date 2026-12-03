"""M3: renewable-only electrolyser minimum-up-time sensitivity (FICO Xpress).

Save beside tier2a_model.py in the ORIGINAL Xpress_Tier2A folder.
No changes to your validated optimisation scripts or their CSV files.

Commands:
    python3 electrolyser_minrun_renewable_six_years.py --pilot
    python3 electrolyser_minrun_renewable_six_years.py
    python3 electrolyser_minrun_renewable_six_years.py --extended

--pilot    2025 only, D=1 and D=3 (check the formulation first)
default    2020-2025, D=1 and D=3 (professor's main comparison)
--extended 2020-2025, D=1,3,5,7 (resumes saved results)

IMPORTANT: These MIPs use electricity ONLY from demand-first renewable surplus.
No grid purchases, no new solar, no battery. A daily on/off minimum load is
not equivalent to detailed hourly electrolyser scheduling.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import time

import numpy as np
import xpress as xp

from tier2a_model import ModelConfig, load_data

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(parents=True, exist_ok=True)

# Professor's finite capacity bound for binary linearisation (MW).
# Check separately if any optimal capacity sits close to this bound.
H_MAX_MW = 300.0
MIN_LOAD = 0.20
MIP_REL_GAP = 0.005    # 0.5% relative MIP optimality tolerance

PILOT_FILE = OUT / "electrolyser_minrun_renewable_2025.csv"
SIX_YEAR_FILE = OUT / "electrolyser_minrun_renewable_six_years.csv"

COLUMNS = [
    "sample", "minimum_run_days", "electrolyser_mw",
    "hydrogen_tonnes_per_year", "annual_incremental_gbp",
    "days_on_total", "annual_days_on_average", "total_starts",
    "total_stops", "annual_renewable_h2_mwh", "annual_grid_purchase_mwh",
    "yearly_offtake_limit_tonnes", "max_electrolyser_mw_bound",
    "solver_status", "target_relative_mip_gap", "solve_seconds",
]


def solve_minrun(df, cfg, d, sample, seconds):
    """Optimise one common H across every day/year in df with minimum up-time d."""
    n = len(df)
    years = df["date"].dt.year.to_numpy()
    unique_years = np.unique(years)
    n_years = len(unique_years)

    wind = df["wind_available_mwh"].to_numpy(dtype=float)
    demand = df["residual_demand_mwh"].to_numpy(dtype=float)
    surplus = np.maximum(wind - demand, 0.0)

    # Exactly match tier2a_model.solve_hydrogen_only economics.
    r = float(cfg.discount_rate)
    crf = r * (1 + r)**25 / ((1 + r)**25 - 1)
    annual_h_cost_per_mw = 2_010_000.0 * (crf + 0.0275)
    variable_cost_per_kg = 0.003114423 * 39.4
    net_h_value_per_mwh = (
        (cfg.hydrogen_price_per_kg - variable_cost_per_kg)
        * 1000.0 / cfg.hydrogen_kwh_per_kg
    )

    p = xp.problem(name=f"M3_renewable_minrun_{sample}_D{d}")
    p.controls.outputlog = 0
    p.controls.miprelstop = MIP_REL_GAP
    # Negative MAXTIME is a hard time limit even without an integer solution.
    p.controls.maxtime = -int(seconds)

    H = p.addVariable(lb=0.0, ub=H_MAX_MW, name="electrolyser_mw")
    h2 = [
        p.addVariable(lb=0.0, ub=float(surplus[t]), name=f"hydrogen_mwh_{t}")
        for t in range(n)
    ]
    on = [p.addVariable(vartype=xp.binary, name=f"on_{t}") for t in range(n)]
    start = [p.addVariable(vartype=xp.binary, name=f"start_{t}") for t in range(n)]
    stop = [p.addVariable(vartype=xp.binary, name=f"stop_{t}") for t in range(n)]

    # If on=1: 20%-100% of installed H throughout this modelled day.
    # If off: zero H2 electricity input.
    p.addConstraint(h2[t] <= 24.0 * H for t in range(n))
    p.addConstraint(h2[t] <= 24.0 * H_MAX_MW * on[t] for t in range(n))
    p.addConstraint(
        h2[t] >= 24.0 * MIN_LOAD * H
        - 24.0 * MIN_LOAD * H_MAX_MW * (1 - on[t])
        for t in range(n)
    )

    # Unit commitment: on[t]-on[t-1] = start[t]-stop[t].
    # The unit is initially off before the first observation.
    for t in range(n):
        previous_on = 0 if t == 0 else on[t - 1]
        p.addConstraint(on[t] - previous_on == start[t] - stop[t])
        p.addConstraint(start[t] + stop[t] <= 1)
        p.addConstraint(start[t] <= on[t])
        p.addConstraint(stop[t] <= 1 - on[t])

        # If a start occurs in the last D-1 days, it could not finish
        # within the dataset; disallow such starts as a boundary assumption.
        if t + d > n:
            p.addConstraint(start[t] == 0)

    # Professor's past-starts formulation: a start in any of the last D
    # periods requires the unit to be on today. Runs can span year ends.
    for t in range(n):
        first = max(0, t - d + 1)
        p.addConstraint(xp.Sum(start[j] for j in range(first, t + 1)) <= on[t])

    for year in unique_years:
        indices = np.where(years == year)[0]
        p.addConstraint(
            xp.Sum(h2[t] for t in indices)
            <= cfg.hydrogen_offtake_tonnes * cfg.hydrogen_kwh_per_kg
        )

    p.setObjective(
        net_h_value_per_mwh * xp.Sum(h2) / n_years
        - annual_h_cost_per_mw * H,
        sense=xp.maximize,
    )

    started = time.monotonic()
    p.optimize()
    elapsed = time.monotonic() - started
    status = p.attributes.solstatus.name
    if status.lower() not in {"optimal", "feasible"}:
        raise RuntimeError(
            f"D={d} ({sample}) has no usable feasible solution "
            f"within {seconds}s: solver status={status}. "
            "Try a longer --seconds value; do not interpret partial results."
        )

    cap = float(p.getSolution(H))
    h = np.asarray(p.getSolution(h2), dtype=float)
    u = np.asarray(p.getSolution(on), dtype=float)
    st = np.asarray(p.getSolution(start), dtype=float)
    sp = np.asarray(p.getSolution(stop), dtype=float)

    # PHYSICAL, LOGICAL AND COMMERCIAL POST-SOLVE CHECKS
    for values, name in [(u,"on"),(st,"start"),(sp,"stop")]:
        assert np.all(np.abs(values - np.rint(values)) <= 1e-4), name
    u = np.rint(u).astype(int)
    st = np.rint(st).astype(int)
    sp = np.rint(sp).astype(int)

    assert np.all(h >= -1e-4)
    assert np.all(h <= surplus + 1e-4), "Nonrenewable hydrogen electricity detected"
    assert np.all(h <= 24.0 * cap + 1e-4)
    assert np.all(h <= 24.0 * H_MAX_MW * u + 1e-4)
    assert np.all(h >= 24.0 * MIN_LOAD * cap * u - 1e-4)
    assert np.array_equal(u - np.r_[0,u[:-1]], st - sp)
    assert np.all(st + sp <= 1)
    assert np.all(st <= u)
    assert np.all(sp <= 1 - u)
    for t in np.flatnonzero(st):
        assert t + d <= n
        assert np.all(u[t:t + d] == 1), f"Minimum up-time violated at day {t}"
    for year in unique_years:
        tonnes = h[years == year].sum() / cfg.hydrogen_kwh_per_kg
        assert tonnes <= cfg.hydrogen_offtake_tonnes + 1e-4

    value = float(p.attributes.objval)
    if cap > H_MAX_MW - 0.5:
        print(
    f"WARNING: Electrolyser near the {H_MAX_MW:.0f}-MW bound; "
    "sensitivity check needed.",
    flush=True
    )
    if status.lower() == "feasible":
        print("WARNING: Feasible incumbent, not proven optimal; compare with care.", flush=True)

    return {
        "sample":sample, "minimum_run_days":int(d),
        "electrolyser_mw":cap,
        "hydrogen_tonnes_per_year":h.sum()/cfg.hydrogen_kwh_per_kg/n_years,
        "annual_incremental_gbp":value,
        "days_on_total":int(u.sum()),
        "annual_days_on_average":float(u.sum())/n_years,
        "total_starts":int(st.sum()), "total_stops":int(sp.sum()),
        "annual_renewable_h2_mwh":h.sum()/n_years,
        "annual_grid_purchase_mwh":0.0,
        "yearly_offtake_limit_tonnes":float(cfg.hydrogen_offtake_tonnes),
        "max_electrolyser_mw_bound":H_MAX_MW,
        "solver_status":status,
        "target_relative_mip_gap":MIP_REL_GAP,
        "solve_seconds":round(elapsed,2),
    }


def load_saved(path):
    if not path.exists():
        return {}
    with path.open(newline="",encoding="utf-8") as f:
        records=list(csv.DictReader(f))
    return {int(r["minimum_run_days"]):r for r in records}


def save_all(path, results):
    temp=path.with_suffix(".tmp")
    with temp.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=COLUMNS)
        writer.writeheader()
        for d in sorted(results):
            writer.writerow(results[d])
    temp.replace(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot",action="store_true",help="2025 only: D=1,3")
    parser.add_argument("--extended",action="store_true",help="Six years: D=1,3,5,7")
    parser.add_argument("--seconds",type=int,default=600,
                        help="Hard time limit per Xpress solve; default 600 seconds")
    args=parser.parse_args()
    if args.pilot and args.extended:
        parser.error("Use either --pilot or --extended, not both")
    if args.seconds < 30:
        parser.error("--seconds must be >=30")

    df=load_data().sort_values("date").reset_index(drop=True)
    if args.pilot:
        df=df.loc[df["date"].dt.year==2025].copy().reset_index(drop=True)
        output=PILOT_FILE
        sample="2025"
    else:
        assert len(df)==2192 and df["date"].dt.year.nunique()==6
        output=SIX_YEAR_FILE
        sample="2020_2025"

    cfg=ModelConfig()
    cfg.solar_mwp=0.0
    cfg.hydrogen_price_per_kg=9.50
    cfg.hydrogen_offtake_tonnes=5000.0

    requested=(1,3,5,7) if args.extended else (1,3)
    saved=load_saved(output)
    print(f"\n===== M3 RENEWABLE-ONLY MINIMUM RUN-TIME ({sample}) =====",flush=True)
    print("Lecturer prices | zero solar | zero battery | GRID PURCHASES DISALLOWED",flush=True)
    print(f"Requested minimum run lengths: {requested}; gap target 0.5%; limit {args.seconds}s/run",flush=True)
    print(f"Existing checkpoint: {len(saved)} result(s)",flush=True)

    for d in requested:
        if d in saved:
            print(f"D={d}: using saved result",flush=True)
            continue
        print(f"\nSolving D={d} days on {len(df)} daily observations ...",flush=True)
        row=solve_minrun(df,cfg,d,sample,args.seconds)
        saved[d]=row
        save_all(output,saved)
        print(f"D={d}: H={row['electrolyser_mw']:.3f} MW | "
              f"H2={row['hydrogen_tonnes_per_year']:.1f} t/y | "
              f"value=£{row['annual_incremental_gbp']/1e6:.3f}m/y | "
              f"on={row['days_on_total']}d | "
              f"starts={row['total_starts']} | status={row['solver_status']}",flush=True)
        print(f"Checkpoint saved to: {output}",flush=True)

    if 1 in saved and 3 in saved:
        d1=float(saved[1]["annual_incremental_gbp"])
        d3=float(saved[3]["annual_incremental_gbp"])
        diff=d3-d1
        print("\n===== MINIMUM-RUN-TIME COMPARISON =====",flush=True)
        print(f"D=1: £{d1:,.2f}/year",flush=True)
        print(f"D=3: £{d3:,.2f}/year",flush=True)
        print(f"Change: £{diff:,.2f}/year ({100*diff/max(abs(d1),1):.2f}%)",flush=True)
        if diff > 1.0:
            print("NOTE: D=3 reported above D=1. This is not evidence that stricter "
                  "minimum run times help; check the 0.5% MIP gap and bound.",flush=True)
        if not args.pilot:
            ref=15_044_608.17
            delta=abs(d1-ref)
            print(f"D=1 vs previously validated 20%-minimum result: "
                  f"£{delta:,.0f} difference",flush=True)
            if delta > 0.015 * abs(ref):
                print("WARNING: D=1 differs from prior six-year min-load MIP by >1.5%; investigate.",flush=True)

    print(f"\nM3 RENEWABLE MINIMUM RUN-TIME RUN COMPLETED. Results: {output}",flush=True)


if __name__=="__main__":
    main()
