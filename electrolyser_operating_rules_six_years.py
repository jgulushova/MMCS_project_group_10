"""

Six-year sensitivity: electrolyser operating rules, preserving core models.

Place beside tier2a_model.py and electrolyser_operating_rules_pilot.py.
Uses lecturer electricity prices and renewable-only wind surplus as the reference.
Adds separate grid-purchase scenarios, which MUST NOT be described as
renewable-only hydrogen. Does not overwrite the 2025 pilot output.
"""
from pathlib import Path
import numpy as np
import pandas as pd

from tier2a_model import ModelConfig, load_data, solve_hydrogen_only
from electrolyser_operating_rules_pilot import solve_rule

OUT = Path(__file__).resolve().parent / "output"
OUT.mkdir(exist_ok=True)

# First complete the 6-year LP + min-load MIP comparison.
# Turn on the 3-day MIP only after these have passed.
RUN_MINRUN_3_DAYS = False


def main():
    df = load_data()
    assert df["date"].dt.year.nunique() == 6
    assert len(df) == 2192

    cfg = ModelConfig()
    cfg.solar_mwp = 0.0
    cfg.hydrogen_price_per_kg = 9.50
    cfg.hydrogen_offtake_tonnes = 5000.0

    print("===== SIX-YEAR ELECTROLYSER RULE COMPARISON =====")
    print("2020–2025 | lecturer electricity prices | no solar/battery")
    print("Grid buying is permitted ONLY in the named grid scenarios.")

    reference = solve_hydrogen_only(df, cfg)
    assert np.isclose(reference["electrolyser_mw"], 87.793228678, atol=0.001)
    assert np.isclose(reference["annual_incremental_value"], 15104796.672, atol=1.0)

    rules = [
        ("flexible_renewable", 3),
        ("min20_when_on_renewable", 3),
        ("always_on20_with_grid", 3),
    ]
    if RUN_MINRUN_3_DAYS:
        rules.append(("minrun_with_grid", 3))

    rows = []
    for rule, k in rules:
        print(f"\nSolving {rule} across all six years...", flush=True)
        result = solve_rule(df, cfg, rule, minimum_run_days=k)
        result["year_sample"] = "2020_2025"
        result["electricity_price_scenario"] = "lecturer_original"
        result["grid_purchases_allowed"] = rule in {
            "always_on20_with_grid", "minrun_with_grid"
        }
        rows.append(result)

    table = pd.DataFrame(rows)
    flexible = table.iloc[0]
    min_load = table.iloc[1]

    assert np.isclose(flexible["electrolyser_mw"],
                      reference["electrolyser_mw"], atol=0.001)
    assert np.isclose(flexible["annual_incremental_gbp"],
                      reference["annual_incremental_value"], atol=1.0)
    assert min_load["annual_incremental_gbp"] <= (
        flexible["annual_incremental_gbp"] + 1.0
    )
    assert table["solution_status"].str.upper().isin(["OPTIMAL", "FEASIBLE"]).all()

    table["grid_share_of_h2_electricity_percent"] = (
        100 * table["annual_grid_purchase_mwh"] /
        (table["annual_grid_purchase_mwh"] + table["annual_renewable_h2_mwh"])
    ).fillna(0.0)
    table["change_vs_flexible_gbp_per_year"] = (
        table["annual_incremental_gbp"] - flexible["annual_incremental_gbp"]
    )

    path = OUT / "electrolyser_operating_rules_six_years.csv"
    table.to_csv(path, index=False)
    print("\n===== SIX-YEAR OPERATING RULE RESULTS =====")
    cols = ["rule", "electrolyser_mw", "hydrogen_tonnes_per_year",
            "annual_grid_purchase_mwh", "grid_share_of_h2_electricity_percent",
            "annual_incremental_gbp", "change_vs_flexible_gbp_per_year",
            "solution_status"]
    print(table[cols].round(2).to_string(index=False))
    print("\nSIX-YEAR FLEXIBLE REFERENCE REPRODUCED: PASSED")
    print("MINIMUM-LOAD FEASIBILITY CHECK: PASSED")
    print("SIX-YEAR ELECTROLYSER OPERATING RULES: COMPLETED")
    print(f"Saved: {path}")


if __name__ == "__main__":
    main()
