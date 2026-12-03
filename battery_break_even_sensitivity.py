"""Battery investment break-even under the validated six-year Xpress models.

Place this new file in Xpress_Tier2A, next to tier2a_model.py,
joint_with_solar.py, market_dispatch_model.py, and final_price_scenario_tables.py.
Run this file only; it does not change any existing model or output file.

For each scenario, lower the battery cost until the optimiser first selects
battery capacity, then bracket the economic threshold by bisection.  The
threshold is conditional on DAILY (not hourly) dispatch, current hydrogen
assumptions, zero battery O&M, and the model's existing storage constraints.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import math
import pandas as pd

from tier2a_model import ModelConfig
from joint_with_solar import solve_joint
from market_dispatch_model import solve_market
from final_price_scenario_tables import build_price_cases

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)

BASE_EUR_PER_MWH = 288_000.0
# Coarse sweep relative to the base battery CAPEX, stopping after first build.
SWEEP_FRACTIONS = [1.0, 0.5, 0.25, 0.10, 0.05, 0.02, 0.005]
# Six extra solves refine the cost boundary to about a few percent.
REFINEMENT_STEPS = 6
SELECTED_BATTERY_MW = 0.01
SOLAR_MWP = 0.0  # Tier 1, isolates battery investment; change only intentionally.


@dataclass(frozen=True)
class Scenario:
    label: str
    price_case: str
    dispatch: str
    grid_limit_mw: Optional[float]


SCENARIOS = [
    Scenario("demand_first_lecturer", "lecturer_original", "demand_first", None),
    Scenario("demand_first_ofgem", "ofgem_monthly_scaled", "demand_first", None),
    Scenario("market_ofgem_grid1125", "ofgem_monthly_scaled", "market", 1125.0),
]


def run_optimisation(df, scenario, battery_eur_per_mwh):
    cfg = ModelConfig()
    cfg.tier = "2A" if SOLAR_MWP else "1"
    cfg.solar_mwp = SOLAR_MWP
    cfg.hydrogen_price_per_kg = 9.50
    cfg.hydrogen_offtake_tonnes = 5000.0
    cfg.battery_capex_eur_per_mwh = float(battery_eur_per_mwh)

    if scenario.dispatch == "demand_first":
        sol = solve_joint(df, cfg)
        annual_value = float(sol["incremental"])
        hydrogen_tonnes = float(sol["hydrogen_tonnes"])
        charged = float(sol["battery_charge_mwh"])
        discharged = float(sol["battery_discharge_mwh"])
    elif scenario.dispatch == "market":
        sol = solve_market(df, cfg, grid_export_mw=scenario.grid_limit_mw)
        annual_value = float(sol["annual_incremental_gbp"])
        hydrogen_tonnes = float(sol["hydrogen_tonnes_per_year"])
        charged = float("nan")  # Market solver does not currently return these.
        discharged = float("nan")
    else:
        raise ValueError(scenario.dispatch)

    battery_mw = float(sol["B"])
    if battery_mw < -1e-5 or not math.isfinite(battery_mw):
        raise AssertionError("Battery capacity invalid")
    return {
        "battery_capex_eur_per_mwh": float(battery_eur_per_mwh),
        "battery_capex_gbp_per_mw": float(
            cfg.battery_duration_hours
            * battery_eur_per_mwh * cfg.battery_eur_to_gbp
        ),
        "electrolyser_mw": float(sol["H"]),
        "battery_mw": max(0.0, battery_mw),
        "battery_selected": battery_mw >= SELECTED_BATTERY_MW,
        "annual_net_gbp": annual_value,
        "hydrogen_tonnes_per_year": hydrogen_tonnes,
        "battery_charged_mwh_total_6yr": charged,
        "battery_discharged_mwh_total_6yr": discharged,
    }


def main():
    data_by_price = build_price_cases()
    records = []
    summary = []

    print("\n===== SIX-YEAR BATTERY BREAK-EVEN SENSITIVITY =====")
    print("2020–2025 | solar=0 MWp | hydrogen £9.50/kg | 5000t/year offtake")
    print("Battery O&M=0; daily time step; cost is € per MWh installed")

    for scenario in SCENARIOS:
        print("\n---", scenario.label, "---", flush=True)
        df = data_by_price[scenario.price_case]
        cache = {}

        def evaluate(cost, stage):
            cost = float(cost)
            if cost not in cache:
                print(f"  {stage}: €{cost:,.2f}/MWh ...", flush=True)
                rec = run_optimisation(df, scenario, cost)
                cache[cost] = rec
                records.append({
                    "scenario": scenario.label,
                    "price_benchmark": scenario.price_case,
                    "dispatch": scenario.dispatch,
                    "grid_limit_mw": scenario.grid_limit_mw,
                    "solar_mwp": SOLAR_MWP,
                    "sweep_stage": stage,
                    **rec,
                })
                print(
                    f"      battery={rec['battery_mw']:.3f} MW, "
                    f"hydrogen={rec['electrolyser_mw']:.2f} MW, "
                    f"annual_net=£{rec['annual_net_gbp']/1e6:.3f}m",
                    flush=True,
                )
            return cache[cost]

        reference = evaluate(BASE_EUR_PER_MWH, "reference")
        if reference["battery_selected"]:
            raise AssertionError(
                f"{scenario.label}: battery already selected at the stated "
                f"€{BASE_EUR_PER_MWH:,.0f}/MWh reference cost. Recheck baseline."
            )

        no_build_cost = BASE_EUR_PER_MWH
        build_cost = None
        for fraction in SWEEP_FRACTIONS[1:]:
            cost = BASE_EUR_PER_MWH * fraction
            rec = evaluate(cost, "coarse")
            if rec["battery_selected"]:
                build_cost = cost
                break
            no_build_cost = cost

        if build_cost is None:
            print(
                f"  Battery not selected down to €{no_build_cost:,.0f}/MWh. "
                "No threshold established inside tested range."
            )
            summary.append({
                "scenario": scenario.label,
                "reference_battery_mw": reference["battery_mw"],
                "reference_annual_net_gbp": reference["annual_net_gbp"],
                "break_even_found": False,
                "tested_floor_eur_per_mwh": no_build_cost,
                "threshold_lower_eur_per_mwh": float("nan"),
                "threshold_upper_eur_per_mwh": float("nan"),
                "illustrative_threshold_midpoint_eur_per_mwh": float("nan"),
                "battery_mw_below_threshold": float("nan"),
            })
            continue

        # The economic threshold is between:
        # build_cost (low CAPEX, battery builds) and
        # no_build_cost (high CAPEX, no battery builds).
        for i in range(REFINEMENT_STEPS):
            middle = math.sqrt(build_cost * no_build_cost)
            rec = evaluate(middle, f"refine_{i+1}")
            if rec["battery_selected"]:
                build_cost = middle
            else:
                no_build_cost = middle

        final_built = evaluate(build_cost, "final_built")
        threshold_mid = math.sqrt(build_cost * no_build_cost)
        print(
            "  Approximate first-build battery CAPEX boundary: "
            f"€{build_cost:,.0f}–€{no_build_cost:,.0f}/MWh"
        )
        summary.append({
            "scenario": scenario.label,
            "reference_battery_mw": reference["battery_mw"],
            "reference_annual_net_gbp": reference["annual_net_gbp"],
            "break_even_found": True,
            "tested_floor_eur_per_mwh": float("nan"),
            "threshold_lower_eur_per_mwh": build_cost,
            "threshold_upper_eur_per_mwh": no_build_cost,
            "illustrative_threshold_midpoint_eur_per_mwh": threshold_mid,
            "battery_mw_below_threshold": final_built["battery_mw"],
        })

    raw = pd.DataFrame(records)
    final = pd.DataFrame(summary)
    raw_path = OUT / "battery_break_even_all_runs.csv"
    final_path = OUT / "battery_break_even_summary.csv"
    raw.to_csv(raw_path, index=False)
    final.to_csv(final_path, index=False)

    print("\n===== BATTERY BREAK-EVEN SUMMARY =====")
    print(final.round(3).to_string(index=False))
    print(f"\nSaved: {raw_path}")
    print(f"Saved: {final_path}")
    print("BATTERY BREAK-EVEN SENSITIVITY: COMPLETED")
    print("Interpretation: conditional on simplified DAILY dispatch and cost inputs.")


if __name__ == "__main__":
    main()
