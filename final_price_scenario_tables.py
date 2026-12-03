"""Rebuild labelled Tier 1 / Tier 2A tables for both electricity-price cases.

Run from the Xpress_Tier2A project folder. Requires the existing validated
`joint_with_solar.py`, `market_dispatch_model.py`, `tier2a_model.py`,
cleaned_data/tier2_model_inputs_2020_2025.csv, and
output/electricity_monthly_comparison.csv.

This script does not change existing model code or overwrite previous CSVs.
It runs 42 Xpress LPs (2 prices x 7 solar sizes x 3 dispatch/grid cases).
"""

from pathlib import Path
import numpy as np
import pandas as pd

from tier2a_model import (
    ModelConfig,
    load_data,
    calculate_battery_costs,
)
from joint_with_solar import solve_joint
from market_dispatch_model import solve_market

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)
PRICE_COL = "avg_price_£_per_MWh"

SOLAR_SIZES_MWP = [0.0, 20.0, 50.0, 60.1, 98.0, 500.0, 1000.0]
# Keep separate market-uncapped and market-capped scenarios.
DISPATCH_CASES = [
    ("demand_first", "uncapped", None),
    ("market", "uncapped", None),
    ("market", "illustrative_1125_MW", 1125.0),
]
# Matches the current validated optimisation implementations; centralise later.
H2_CAPEX_PER_MW = 2_010_000.0
H2_FIXED_OPEX_SHARE = 0.0275
H2_LIFETIME_YEARS = 25


def crf(r, n):
    return r * (1 + r) ** n / ((1 + r) ** n - 1)


def build_price_cases():
    base = load_data()
    monthly = pd.read_csv(
        OUT / "electricity_monthly_comparison.csv",
        parse_dates=["month"],
    )
    monthly["period"] = monthly["month"].dt.to_period("M")
    if len(monthly) != 72 or monthly["period"].duplicated().any():
        raise ValueError("Expected 72 unique monthly comparison rows.")
    if (monthly["lecturer_price"] <= 0).any():
        raise ValueError("Nonpositive monthly lecturer average in price mapping.")

    factors = (
        monthly.set_index("period")["ofgem_price"]
        / monthly.set_index("period")["lecturer_price"]
    )
    daily_factors = base["date"].dt.to_period("M").map(factors)
    if daily_factors.isna().any() or not np.isfinite(daily_factors).all():
        raise ValueError("Missing/nonfinite Ofgem scale factor for a model day.")

    ofgem = base.copy()
    ofgem[PRICE_COL] = (
        base[PRICE_COL].to_numpy(dtype=float)
        * daily_factors.to_numpy(dtype=float)
    )

    actual = ofgem.groupby(ofgem["date"].dt.to_period("M"))[PRICE_COL].mean()
    target = monthly.set_index("period")["ofgem_price"].reindex(actual.index)
    if not np.allclose(actual.to_numpy(), target.to_numpy(), atol=1e-5, rtol=0):
        raise AssertionError("Ofgem monthly scaling failed to reproduce source averages.")

    assert np.isclose(base[PRICE_COL].mean(), 47.55, atol=0.05)
    assert np.isclose(ofgem[PRICE_COL].mean(), 105.60, atol=0.05)
    print("LECTURER PRICE MEAN:", round(base[PRICE_COL].mean(), 2), "GBP/MWh")
    print("OFGEM-SCALED MEAN:", round(ofgem[PRICE_COL].mean(), 2), "GBP/MWh")
    print("72-MONTH PRICE MATCH: PASSED")
    return {"lecturer_original": base, "ofgem_monthly_scaled": ofgem}


def financial_metrics(cfg, H, B, annual_net):
    h2_capex = H * H2_CAPEX_PER_MW
    solar_capex = cfg.solar_mwp * cfg.solar_capex_gbp_per_mwp
    battery_capex_per_mw, _ = calculate_battery_costs(cfg)
    battery_capex = B * battery_capex_per_mw
    capex = h2_capex + solar_capex + battery_capex

    r = cfg.discount_rate
    annualised_capex = (
        h2_capex * crf(r, H2_LIFETIME_YEARS)
        + solar_capex * crf(r, cfg.solar_lifetime_years)
        + battery_capex * crf(r, cfg.battery_lifetime_years)
        
    )
    
    fixed_opex = (
        h2_capex * H2_FIXED_OPEX_SHARE
        + cfg.solar_mwp * cfg.solar_opex_gbp_per_mwp_year
        + battery_capex * cfg.battery_fixed_opex_share
    )
    operating_contribution = annual_net + annualised_capex
    payback = (
        capex / operating_contribution
        if capex > 0 and operating_contribution > 0 else np.nan
    )
    net_to_capex = 100 * annual_net / capex if capex > 0 else np.nan
    return dict(
        total_capex_gbp=capex,
        annualised_capex_gbp=annualised_capex,
        annual_fixed_opex_gbp=fixed_opex,
        operating_contribution_gbp=operating_contribution,
        indicative_simple_payback_years=payback,
        annualised_net_value_percent_of_capex=net_to_capex,
    )


def solve_case(df, price_name, mode, grid_name, grid_limit, solar_size):
    cfg = ModelConfig()
    cfg.tier = "1" if solar_size == 0 else "2A"
    cfg.mode = mode
    cfg.solar_mwp = float(solar_size)
    cfg.hydrogen_price_per_kg = 9.50
    cfg.hydrogen_offtake_tonnes = 5000.0

    n_years = df["date"].dt.year.nunique()
    wind = df["wind_available_mwh"].to_numpy(dtype=float)
    demand = df["residual_demand_mwh"].to_numpy(dtype=float)
    solar = df["solar_mwh_per_mwp"].to_numpy(dtype=float)
    prices = df[PRICE_COL].to_numpy(dtype=float)
    available = wind + solar_size * solar
    generation = float(available.sum())
    annual_generation = generation / n_years


    if mode == "demand_first":
        sol = solve_joint(df, cfg)
        H, B = float(sol["H"]), float(sol["B"])
        annual_net = float(sol["incremental"])
        annual_h2_tonnes = float(sol["hydrogen_tonnes"])

        served = np.minimum(available, demand)
        wind_only_served = np.minimum(wind, demand)
        # Recalculate the baseline here instead of calculate_baseline(),
        # which currently hard-codes six years.
        baseline = float(np.sum(wind_only_served * prices) / n_years)
        annual_total = baseline + annual_net
        annual_served = float(served.sum() / n_years)
        annual_demand = float(demand.sum() / n_years)
        served_pct = 100 * annual_served / annual_demand
        annual_export = np.nan  # Not directly modelled in demand-first.

        # Renewable surplus consumed by hydrogen and battery charging;
        # this is not the battery's discharged energy.
        h2_mwh_total = annual_h2_tonnes * cfg.hydrogen_kwh_per_kg * n_years
        charging_mwh_total = float(sol["battery_charge_mwh"])
        discharge_mwh_total = float(sol["battery_discharge_mwh"])
        curtail_total = float(
            np.maximum(available - served, 0).sum()
            - h2_mwh_total - charging_mwh_total
        )
        assert curtail_total >= -1.0
        assert np.isclose(
            generation,
            float(served.sum()) + h2_mwh_total + charging_mwh_total + curtail_total,
            atol=1.0, rtol=0,
        )
        # The current served figure is direct supply only. If any battery
        # is selected, add a battery-served metric before publishing.
        if B > 1e-5 or discharge_mwh_total > 1e-4:
            raise RuntimeError(
                "Battery selected under demand-first: update demand-served "
                "metric to include battery discharge before reporting."
            )
            
    
    else:
        sol = solve_market(df, cfg, grid_export_mw=grid_limit)
        H, B = float(sol["H"]), float(sol["B"])
        annual_net = float(sol["annual_incremental_gbp"])
        annual_h2_tonnes = float(sol["hydrogen_tonnes_per_year"])
        baseline = float(sol["market_baseline"])
        annual_total = float(sol["annual_total_gbp"])
        annual_served = np.nan  # Market exports are not local demand served.
        annual_demand = float(demand.sum() / n_years)
        served_pct = np.nan
        annual_export = float(sol["export_mwh"] / n_years)
        curtail_total = float(sol["curtailed_mwh"])
        h2_mwh_total = annual_h2_tonnes * cfg.hydrogen_kwh_per_kg * n_years
        if B > 1e-5:
            raise RuntimeError(
                "Battery selected under market dispatch: aggregated exports "
                "require explicit storage-loss accounting."
            )
        assert np.isclose(
            generation,
            float(sol["export_mwh"]) + h2_mwh_total + curtail_total,
            atol=1.0, rtol=0,
        )
        assert np.isclose(annual_total - baseline, annual_net, atol=1.0)

    assert np.isfinite(annual_net)
    assert curtail_total >= -1.0
    assert annual_h2_tonnes <= cfg.hydrogen_offtake_tonnes + 1e-4
    data = {
        "price_scenario": price_name,
        "dispatch": mode,
        "grid_scenario": grid_name,
        "grid_limit_mw": np.nan if grid_limit is None else grid_limit,
        "tier": "Tier 1" if solar_size == 0 else "Tier 2A",
        "solar_mwp": solar_size,
        "electrolyser_mw": H,
        "battery_mw": B,
        "hydrogen_price_gbp_per_kg": cfg.hydrogen_price_per_kg,
        "hydrogen_offtake_limit_tonnes_per_year": cfg.hydrogen_offtake_tonnes,
        "hydrogen_produced_tonnes_per_year": annual_h2_tonnes,
        "annual_generation_mwh": annual_generation,
        "annual_residual_demand_mwh": annual_demand,
        "annual_demand_served_mwh": annual_served,
        "demand_served_percent": served_pct,
        "annual_market_exports_mwh": annual_export,
        "annual_hydrogen_input_mwh": h2_mwh_total / n_years,
        "annual_curtailed_mwh": curtail_total / n_years,
        "curtailment_percent": 100 * curtail_total / generation,
        "annual_no_new_investment_baseline_gbp": baseline,
        "annual_incremental_gbp": annual_net,
        "annual_total_value_gbp": annual_total,
    }
    data.update(financial_metrics(cfg, H, B, annual_net))
    return data


def main():
    price_cases = build_price_cases()
    rows = []
    expected = len(price_cases) * len(SOLAR_SIZES_MWP) * len(DISPATCH_CASES)
    counter = 0
    for price_name, df in price_cases.items():
        for mode, grid_name, grid_limit in DISPATCH_CASES:
            for solar_size in SOLAR_SIZES_MWP:
                counter += 1
                print(
                    f"\n[{counter}/{expected}] {price_name} | {mode} | "
                    f"{grid_name} | solar={solar_size:g} MWp",
                    flush=True,
                )
                rows.append(solve_case(
                    df, price_name, mode, grid_name, grid_limit, solar_size
                ))

    result = pd.DataFrame(rows)
    group_cols = ["price_scenario", "dispatch", "grid_scenario"]
    result["solar_net_gain_gbp"] = (
        result["annual_incremental_gbp"]
        - result.groupby(group_cols)["annual_incremental_gbp"].transform("first")
    )

    def get_one(p, d, g, s):
        found = result.loc[
            (result["price_scenario"] == p)
            & (result["dispatch"] == d)
            & (result["grid_scenario"] == g)
            & (result["solar_mwp"] == s)
        ]
        assert len(found) == 1
        return found.iloc[0]

    # Reproduce known results from earlier Xpress runs.
    anchors = [
        ("lecturer_original", "demand_first", "uncapped", 0, 15104796.67),
        ("ofgem_monthly_scaled", "demand_first", "uncapped", 0, 15104796.67),
        ("ofgem_monthly_scaled", "demand_first", "uncapped", 60.1, 15833438.08),
        ("lecturer_original", "market", "uncapped", 0, 27524970.82),
        ("ofgem_monthly_scaled", "market", "illustrative_1125_MW", 0, 15393971.42),
        ("ofgem_monthly_scaled", "market", "illustrative_1125_MW", 1000, 50696933.28),
    ]
    for p, d, g, s, expected_gbp in anchors:
        actual = get_one(p, d, g, s)["annual_incremental_gbp"]
        assert np.isclose(actual, expected_gbp, atol=1.0, rtol=0), (
            f"Previously validated anchor changed: {p}/{d}/{g}/{s}: "
            f"expected {expected_gbp}, got {actual}"
        )

    # A grid restriction cannot improve the maximised total value.
    for price_name in price_cases:
        for s in SOLAR_SIZES_MWP:
            uncapped = get_one(price_name, "market", "uncapped", s)
            capped = get_one(price_name, "market", "illustrative_1125_MW", s)
            assert capped["annual_total_value_gbp"] <= (
                uncapped["annual_total_value_gbp"] + 1.0
            )

    outputs = {
        "final_price_scenario_comparison.csv": result,
        "final_price_scenario_financial.csv": result[
            group_cols + [
                "grid_limit_mw", "tier", "solar_mwp", "electrolyser_mw", "battery_mw",
                "hydrogen_price_gbp_per_kg", "hydrogen_offtake_limit_tonnes_per_year",
                "total_capex_gbp", "annualised_capex_gbp",
                "annual_fixed_opex_gbp", "annual_incremental_gbp",
                "annual_no_new_investment_baseline_gbp", "annual_total_value_gbp",
                "solar_net_gain_gbp", "indicative_simple_payback_years",
                "annualised_net_value_percent_of_capex",
            ]
        ],
        "final_price_scenario_energy.csv": result[
            group_cols + [
                "grid_limit_mw", "tier", "solar_mwp", "electrolyser_mw", "battery_mw",
                "annual_generation_mwh", "annual_residual_demand_mwh",
                "annual_demand_served_mwh", "demand_served_percent",
                "annual_market_exports_mwh", "annual_hydrogen_input_mwh",
                "annual_curtailed_mwh", "curtailment_percent",
            ]
        ],
        "final_price_scenario_solar_benchmarks.csv": result.loc[
            result["solar_mwp"].isin([0.0, 20.0, 50.0, 98.0])
        ].copy(),
    }
    for filename, frame in outputs.items():
        frame.to_csv(OUT / filename, index=False)
        print(f"Saved: output/{filename} ({len(frame)} rows)")

    print("\n===== PRICE-LABELLED INVESTMENT SUMMARY (£m/year) =====")
    display = result.loc[
        result["solar_mwp"].isin([0.0, 60.1, 98.0, 500.0, 1000.0]),
        ["price_scenario", "dispatch", "grid_scenario", "solar_mwp",
         "electrolyser_mw", "battery_mw", "annual_incremental_gbp",
         "solar_net_gain_gbp", "curtailment_percent"],
    ].copy()
    display["annual_incremental_gbp"] /= 1e6
    display["solar_net_gain_gbp"] /= 1e6
    display = display.rename(columns={
        "annual_incremental_gbp": "annual_net_GBP_m",
        "solar_net_gain_gbp": "solar_gain_GBP_m",
    })
    print(display.round(3).to_string(index=False))
    print("\nPREVIOUSLY VALIDATED RESULTS: REPRODUCED")
    print("MARKET GRID OBJECTIVE CHECK: PASSED")
    print("FINAL PRICE-SCENARIO TABLES: COMPLETED")


if __name__ == "__main__":
    main()

    
    
    