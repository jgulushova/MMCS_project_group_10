"""Electrolyser operating-rule sensitivity, deliberately separate from validated models.

First run uses 2025 only (quick LP/MIP pilot). Hydrogen-only / no solar / no
battery to isolate the operating rule. After validating, extend to 2020-2025.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import xpress as xp

from tier2a_model import ModelConfig, load_data, solve_hydrogen_only

OUT = Path(__file__).resolve().parent / "output"
OUT.mkdir(exist_ok=True)

YEAR_TO_TEST = 2025            # Pilot: use one year first
MAX_ELECTROLYSER_MW = 500.0   # Explicit big-M capacity upper bound
MIN_LOAD_FRACTION = 0.20
MIP_REL_GAP = 0.005           # 0.5% for pilot MIP sensitivities


def solve_rule(df, cfg, rule, minimum_run_days=3):
    """Return net value compared with no electrolyser, using identical costs."""
    assert rule in {
        "flexible_renewable",
        "min20_when_on_renewable",
        "always_on20_with_grid",
        "minrun_with_grid",
    }
    years = df["date"].dt.year.to_numpy()
    distinct_years = np.unique(years)
    n_years = len(distinct_years)
    n = len(df)
    wind = df["wind_available_mwh"].to_numpy(float)
    demand = df["residual_demand_mwh"].to_numpy(float)
    prices = df["avg_price_£_per_MWh"].to_numpy(float)
    surplus = np.maximum(wind - demand, 0.0)

    capex_per_mw = 2_010_000.0
    fixed_opex_fraction = 0.0275
    variable_opex_per_kg = 0.003114423 * 39.4
    r = cfg.discount_rate
    crf = r * (1.0 + r) ** 25 / ((1.0 + r) ** 25 - 1.0)
    annual_cost_per_mw = capex_per_mw * (crf + fixed_opex_fraction)
    hydrogen_net_value_per_mwh = (
        (cfg.hydrogen_price_per_kg - variable_opex_per_kg)
        * 1000.0 / cfg.hydrogen_kwh_per_kg
    )

    allow_grid = rule in {"always_on20_with_grid", "minrun_with_grid"}
    is_mip = rule in {"min20_when_on_renewable", "minrun_with_grid"}

    p = xp.problem(name=f"electrolyser_{rule}")
    p.controls.outputlog = 0
    if is_mip:
        p.controls.miprelstop = MIP_REL_GAP

    H = p.addVariable(lb=0, ub=MAX_ELECTROLYSER_MW, name="hydrogen_MW")
    green = [p.addVariable(lb=0, name=f"green_{t}") for t in range(n)]
    bought = [
        p.addVariable(lb=0, ub=xp.infinity if allow_grid else 0,
                      name=f"grid_bought_{t}")
        for t in range(n)
    ]
    on = ([p.addVariable(vartype=xp.binary, name=f"on_{t}") for t in range(n)]
          if is_mip else [])

    p.addConstraint(green[t] <= float(surplus[t]) for t in range(n))
    p.addConstraint(green[t] + bought[t] <= 24.0 * H for t in range(n))

    if rule == "always_on20_with_grid":
        p.addConstraint(
            green[t] + bought[t] >= 24.0 * MIN_LOAD_FRACTION * H
            for t in range(n)
        )

    if is_mip:
        # Off means zero production. On means >=20% of installed capacity.
        # Both bounds are needed; the big-M only linearises the on/off logic.
        p.addConstraint(
            green[t] + bought[t] <= 24.0 * MAX_ELECTROLYSER_MW * on[t]
            for t in range(n)
        )
        p.addConstraint(
            green[t] + bought[t]
            >= 24.0 * MIN_LOAD_FRACTION * H
            - 24.0 * MIN_LOAD_FRACTION * MAX_ELECTROLYSER_MW * (1 - on[t])
            for t in range(n)
        )

    if rule == "minrun_with_grid":
        k = minimum_run_days
        starts = [p.addVariable(vartype=xp.binary, name=f"start_{t}")
                  for t in range(n)]
        for t in range(n):
            if t == 0:
                p.addConstraint(starts[t] == on[t])
            else:
                p.addConstraint(starts[t] >= on[t] - on[t - 1])
                p.addConstraint(starts[t] <= on[t])
                p.addConstraint(starts[t] <= 1 - on[t - 1])
            if t + k <= n:
                p.addConstraint(xp.Sum(on[j] for j in range(t, t + k))
                                >= k * starts[t])
            else:
                # Conservative boundary: don't initiate a run that cannot
                # finish within the sample. Doesn't impose a shut-down.
                p.addConstraint(starts[t] == 0)

    # Same annual hydrogen offtake bound as original model.
    for year in distinct_years:
        idx = np.where(years == year)[0]
        p.addConstraint(
            xp.Sum(green[t] + bought[t] for t in idx)
            <= cfg.hydrogen_offtake_tonnes * cfg.hydrogen_kwh_per_kg
        )

    p.setObjective(
        hydrogen_net_value_per_mwh * xp.Sum(green[t] + bought[t]
                                              for t in range(n)) / n_years
        - xp.Sum(float(prices[t]) * bought[t] for t in range(n)) / n_years
        - annual_cost_per_mw * H,
        sense=xp.maximize,
    )
    p.optimize()

    status = p.attributes.solstatus.name
    print(f"Xpress solution: {status}")
    if status.lower() not in {"optimal", "feasible"}:
        raise RuntimeError(f"No usable Xpress solution for {rule}: {status}")

    capacity = float(p.getSolution(H))
    green_sol = np.array(p.getSolution(green), dtype=float)
    grid_sol = np.array(p.getSolution(bought), dtype=float)
    h2_sol = green_sol + grid_sol
    assert np.all(green_sol <= surplus + 1e-4)
    assert np.all(h2_sol <= 24 * capacity + 1e-4)
    assert np.all(grid_sol >= -1e-4)
    if not allow_grid:
        assert np.max(abs(grid_sol)) < 1e-4
    if is_mip:
        on_sol = np.array(p.getSolution(on), dtype=float)
        assert np.all(np.abs(on_sol - np.rint(on_sol)) < 1e-4)
        assert np.all(h2_sol <= 24 * MAX_ELECTROLYSER_MW * on_sol + 1e-4)
        assert np.all(h2_sol >= 4.8 * capacity
                      - 4.8 * MAX_ELECTROLYSER_MW * (1 - on_sol) - 1e-4)
        if rule == "minrun_with_grid":
            for t in range(n):
                if on_sol[t] > 0.5 and (t == 0 or on_sol[t - 1] < 0.5):
                    assert t + minimum_run_days <= n
                    assert np.all(on_sol[t:t + minimum_run_days] > 0.5)
        days_on = int(np.rint(on_sol.sum()))
    else:
        days_on = n if rule == "always_on20_with_grid" and capacity > 1e-5 else None
        if rule == "always_on20_with_grid":
            assert np.all(h2_sol >= 4.8 * capacity - 1e-4)

    for year in distinct_years:
        tonnes = h2_sol[years == year].sum() / cfg.hydrogen_kwh_per_kg
        assert tonnes <= cfg.hydrogen_offtake_tonnes + 1e-4

    return {
        "rule": rule if rule != "minrun_with_grid"
                else f"minrun_{minimum_run_days}_days_grid",
        "year_sample": YEAR_TO_TEST,
        "electrolyser_mw": capacity,
        "hydrogen_tonnes_per_year": h2_sol.sum() / cfg.hydrogen_kwh_per_kg / n_years,
        "annual_grid_purchase_mwh": grid_sol.sum() / n_years,
        "annual_grid_purchase_cost_gbp": float(np.dot(prices, grid_sol)) / n_years,
        "annual_renewable_h2_mwh": green_sol.sum() / n_years,
        "days_on": days_on,
        "annual_incremental_gbp": float(p.attributes.objval),
        "solution_status": status,
    }


def main():
    full = load_data()
    df = full.loc[full["date"].dt.year == YEAR_TO_TEST].copy().reset_index(drop=True)
    cfg = ModelConfig()
    cfg.solar_mwp = 0.0
    cfg.hydrogen_price_per_kg = 9.50
    cfg.hydrogen_offtake_tonnes = 5000.0
    print(f"===== ELECTROLYSER OPERATING RULES: {YEAR_TO_TEST} PILOT =====")
    print("No solar, no battery. Lecturer electricity prices. Grid purchases only in named scenarios.")

    reference = solve_hydrogen_only(df, cfg)
    print("Original hydrogen-only Xpress value:",
          round(reference["annual_incremental_value"], 2))

    rules = [
        ("flexible_renewable", 0),
        ("min20_when_on_renewable", 0),
        ("always_on20_with_grid", 0),
        ("minrun_with_grid", 3),
    ]
    rows = []
    for rule, k in rules:
        print(f"\nSolving: {rule}" + (f" (k={k})" if k else ""), flush=True)
        rows.append(solve_rule(df, cfg, rule, minimum_run_days=k or 3))

    out = pd.DataFrame(rows)
    assert np.isclose(out.iloc[0]["annual_incremental_gbp"],
                      reference["annual_incremental_value"], atol=1, rtol=0)
    assert np.isclose(out.iloc[0]["electrolyser_mw"],
                      reference["electrolyser_mw"], atol=1e-3, rtol=0)
    # Tighter operation without grid cannot beat the flexible reference.
    assert out.iloc[1]["annual_incremental_gbp"] <= out.iloc[0]["annual_incremental_gbp"] + 1.0

    path = OUT / "electrolyser_operating_rules_pilot.csv"
    out.to_csv(path, index=False)
    print("\n===== OPERATING RULE COMPARISON =====")
    print(out[["rule", "electrolyser_mw", "hydrogen_tonnes_per_year",
               "annual_grid_purchase_mwh", "annual_grid_purchase_cost_gbp",
               "annual_incremental_gbp", "solution_status"]]
          .round(2).to_string(index=False))
    print("\nFLEXIBLE REFERENCE REPRODUCED: PASSED")
    print("ELECTROLYSER OPERATING RULE PILOT: COMPLETED")
    print(f"Saved: {path.name}")


if __name__ == "__main__":
    main()
