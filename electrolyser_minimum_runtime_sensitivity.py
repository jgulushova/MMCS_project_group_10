"""
Minimum electrolyser run-time sensitivity (k=3, 5, 7 days).

IMPORTANT:
- Uses hydrogen-only, no new solar, no battery, lecturer electricity prices.
- Grid purchases are allowed in these minimum-runtime sensitivities.
- The hydrogen is therefore NOT necessarily 100% renewable.
- START WITH 2025; optional 2020-2025 runs can be switched on below.

"""
from pathlib import Path
import numpy as np
import pandas as pd

from tier2a_model import ModelConfig, load_data
from electrolyser_operating_rules_pilot import solve_rule

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "output"
OUTPUT.mkdir(exist_ok=True)

RUN_SIX_YEAR_SENSITIVITY = False  # Turn True ONLY after the 2025 pilot passes.
MINIMUM_RUN_LENGTHS = (3, 5, 7)


def make_config():
    cfg = ModelConfig()
    cfg.solar_mwp = 0.0
    cfg.hydrogen_price_per_kg = 9.50
    cfg.hydrogen_offtake_tonnes = 5000.0
    return cfg


def compare(df, sample_name):
    cfg = make_config()
    assert df["date"].is_monotonic_increasing
    assert df["date"].is_unique
    assert len(df) > 7

    print(f"\n===== MINIMUM RUN TIME: {sample_name} =====", flush=True)
    print("Lecturer electricity prices | 0 MWp solar | 0 MW battery")
    print("Grid purchases are permitted in EVERY scenario listed below.")
    print("The binary MIPs use the pre-existing 0.5% relative MIP-gap setting.")

    rows = []
    scenarios = [("always_on20_with_grid", None)] + [
        ("minrun_with_grid", k) for k in MINIMUM_RUN_LENGTHS
    ]
    for rule, k in scenarios:
        description = "always-on" if k is None else f"minimum {k}-day run"
        print(f"\nSolving {sample_name}: {description} ...", flush=True)
        result = solve_rule(df, cfg, rule,
                            minimum_run_days=k if k is not None else 3)
        result["year_sample"] = sample_name
        result["minimum_run_days"] = k if k is not None else "always_on"
        result["grid_share_percent"] = (
            100.0 * result["annual_grid_purchase_mwh"] /
            (result["annual_grid_purchase_mwh"] +
             result["annual_renewable_h2_mwh"])
            if (result["annual_grid_purchase_mwh"] +
                result["annual_renewable_h2_mwh"]) > 0 else 0.0
        )
        assert result["solution_status"].lower() in ("optimal", "feasible")
        rows.append(result)

    results = pd.DataFrame(rows)
    baseline = results.loc[results["rule"] == "always_on20_with_grid"]
    assert len(baseline) == 1
    results["change_vs_always_on_gbp_year"] = (
        results["annual_incremental_gbp"] -
        baseline.iloc[0]["annual_incremental_gbp"]
    )
    return results


def main():
    full = load_data().sort_values("date").reset_index(drop=True)
    pilot_df = full.loc[full["date"].dt.year == 2025].copy().reset_index(drop=True)
    assert len(pilot_df) == 365

    result_2025 = compare(pilot_df, "2025")
    outfile = OUTPUT / "electrolyser_minimum_runtime_2025.csv"
    result_2025.to_csv(outfile, index=False)
    columns = ["rule", "minimum_run_days", "electrolyser_mw", "days_on",
               "hydrogen_tonnes_per_year", "annual_grid_purchase_mwh",
               "grid_share_percent", "annual_grid_purchase_cost_gbp",
               "annual_incremental_gbp", "change_vs_always_on_gbp_year",
               "solution_status"]
    print("\n===== 2025 MINIMUM RUN TIME COMPARISON =====")
    print(result_2025[columns].round(2).to_string(index=False))
    print(f"Saved: {outfile}")
    print("2025 MINIMUM RUN TIME SENSITIVITY: COMPLETED")

    if RUN_SIX_YEAR_SENSITIVITY:
        assert len(full) == 2192
        result_six = compare(full, "2020_2025")
        outfile_six = OUTPUT / "electrolyser_minimum_runtime_six_years.csv"
        result_six.to_csv(outfile_six, index=False)
        print("\n===== SIX-YEAR MINIMUM RUN TIME COMPARISON =====")
        print(result_six[columns].round(2).to_string(index=False))
        print(f"Saved: {outfile_six}")
        print("SIX-YEAR MINIMUM RUN TIME SENSITIVITY: COMPLETED")
    else:
        print("\nSix-year MIP test deliberately OFF to keep this first run quick.")
        print("If 2025 results pass and runtime is acceptable, set")
        print("RUN_SIX_YEAR_SENSITIVITY = True for the full sample.")


if __name__ == "__main__":
    main()
