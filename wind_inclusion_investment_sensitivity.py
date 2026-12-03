"""Test possible client-wind double counting without changing any validated model.

Run from the Xpress_Tier2A project folder, alongside:
    tier2a_model.py, joint_with_solar.py, final_price_scenario_tables.py

Uses raw demand and national total generation to recover exact residual demand
BEFORE national generation containing the client's wind is accounted for.
Where the cleaned series had an imputed *zero* residual, the pre-clipped
signed demand gap cannot be reconstructed. We therefore bracket the possible
embedded-wind residual with two transparent bounds, rather than invent it.

This is a CONDITIONAL sensitivity. The supplied data does not establish whether
the client's wind farm is embedded in national generation. Do NOT replace the
original demand-first base case with either sensitivity without justification.
"""
from pathlib import Path
import numpy as np
import pandas as pd

from tier2a_model import ModelConfig
from joint_with_solar import solve_joint
from final_price_scenario_tables import build_price_cases

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(parents=True, exist_ok=True)
RAW = ROOT / "data_inputs"
PRICE = "avg_price_£_per_MWh"
SOLAR_CASES = (0.0, 98.0)


def residual_variants(cleaned):
    demand_raw = pd.read_csv(RAW / "daily_demand.csv")
    demand_raw["date"] = (
        pd.to_datetime(demand_raw["startTime"], utc=True)
        .dt.tz_localize(None).dt.normalize()
    )
    generation_raw = pd.read_csv(
        RAW / "daily_generation_total.csv", parse_dates=["date"]
    )

    if demand_raw["date"].duplicated().any() or generation_raw["date"].duplicated().any():
        raise ValueError("Duplicate dates in raw inputs")

    temp = cleaned[["date", "residual_demand_mwh", "wind_available_mwh",
                    "demand_imputed", "total_MW_imputed"]].merge(
        demand_raw[["date", "demand"]], on="date", how="left", validate="one_to_one"
    ).merge(
        generation_raw[["date", "total_MW"]], on="date", how="left",
        validate="one_to_one"
    )

    R = temp["residual_demand_mwh"].to_numpy(dtype=float)
    W = temp["wind_available_mwh"].to_numpy(dtype=float)
    imputed = (
        temp["demand_imputed"].astype(bool).to_numpy()
        | temp["total_MW_imputed"].astype(bool).to_numpy()
    )
    observed = ~imputed
    D = temp["demand"].to_numpy(dtype=float)
    G = temp["total_MW"].to_numpy(dtype=float)

    if not np.isfinite(D[observed]).all() or not np.isfinite(G[observed]).all():
        raise AssertionError("Non-imputed dates must be present in raw inputs")
    source_R = 24.0 * np.maximum(D[observed] - G[observed], 0.0)
    if not np.allclose(source_R, R[observed], atol=0.01, rtol=0):
        raise AssertionError("Raw demand / national generation does not reproduce clean residual")

    # Exact un-clipped signed residual on all observed days.
    embedded_low = np.empty(len(cleaned))
    embedded_high = np.empty(len(cleaned))
    exact_R = np.maximum(24.0 * (D[observed] - G[observed]) + W[observed], 0.0)
    embedded_low[observed] = exact_R
    embedded_high[observed] = exact_R

    # If clean residual is positive, the underlying gap must be +R; embedding
    # the wind adds exactly W. Even if that day's original inputs were imputed.
    flagged_positive = imputed & (R > 0.0)
    embedded_low[flagged_positive] = R[flagged_positive] + W[flagged_positive]
    embedded_high[flagged_positive] = R[flagged_positive] + W[flagged_positive]

    # If an imputed residual was clipped to zero, its underlying gap is unknown
    # but <= 0. Adding W gives an adjusted residual between 0 and W.
    flagged_zero = imputed & (R == 0.0)
    embedded_low[flagged_zero] = 0.0
    embedded_high[flagged_zero] = W[flagged_zero]

    if not np.all(flagged_positive | flagged_zero | observed):
        raise AssertionError("Unexpected negative residual in clean data")
    if not np.all(embedded_low >= -1e-6) or not np.all(embedded_high >= embedded_low - 1e-6):
        raise AssertionError("Invalid wind embedding bounds")

    print("===== WIND INCLUSION DATA AUDIT =====")
    print("Observed dates verified against raw files:", int(observed.sum()))
    print("Imputed dates:", int(imputed.sum()))
    print("Imputed dates with clipped zero residual:", int(flagged_zero.sum()))
    print("Annual difference between embedded bounds (MWh/year):",
          round(float((embedded_high - embedded_low).sum() / 6), 2))
    print("ORIGINAL RESIDUAL RECONSTRUCTION: PASSED")
    return {
        "original_constructed_residual": R,
        "embedded_wind_lower_bound": embedded_low,
        "embedded_wind_upper_bound": embedded_high,
    }


def main():
    prices = build_price_cases()
    base = prices["lecturer_original"]
    demands = residual_variants(base)
    records = []

    for price_name, source in prices.items():
        for residual_name, demand_array in demands.items():
            df = source.copy()
            df["residual_demand_mwh"] = demand_array
            wind = df["wind_available_mwh"].to_numpy(dtype=float)
            p = df[PRICE].to_numpy(dtype=float)
            solar_profile = df["solar_mwh_per_mwp"].to_numpy(dtype=float)
            baseline_served = np.minimum(wind, demand_array)
            baseline_gbp_year = float(np.sum(baseline_served * p) / 6)

            for S in SOLAR_CASES:
                cfg = ModelConfig()
                cfg.tier = "1" if S == 0 else "2A"
                cfg.solar_mwp = S
                cfg.hydrogen_price_per_kg = 9.50
                cfg.hydrogen_offtake_tonnes = 5000.0
                print(f"\nSolving {price_name} | {residual_name} | solar={S} MWp", flush=True)
                sol = solve_joint(df, cfg)
                H, B = float(sol["H"]), float(sol["B"])
                if B > 1e-4:
                    raise RuntimeError("Battery selected: direct-demand-served metric needs discharge")

                available = wind + S * solar_profile
                served = np.minimum(available, demand_array)
                annual_net = float(sol["incremental"])
                h2_annual = float(sol["hydrogen_tonnes"])
                h2_energy_annual = h2_annual * cfg.hydrogen_kwh_per_kg
                charged_annual = float(sol["battery_charge_mwh"]) / 6
                surplus_annual = float(np.maximum(available - served, 0).sum()) / 6
                curtailed_annual = surplus_annual - h2_energy_annual - charged_annual
                if curtailed_annual < -1.0:
                    raise AssertionError("Negative curtailed energy in conditional scenario")

                records.append({
                    "price_scenario": price_name,
                    "residual_demand_interpretation": residual_name,
                    "solar_mwp": S,
                    "electrolyser_mw": H,
                    "battery_mw": B,
                    "hydrogen_tonnes_year": h2_annual,
                    "annual_incremental_net_gbp": annual_net,
                    "annual_wind_only_baseline_gbp": baseline_gbp_year,
                    "annual_total_modelled_value_gbp": baseline_gbp_year + annual_net,
                    "annual_demand_mwh": float(demand_array.sum() / 6),
                    "annual_direct_demand_served_mwh": float(served.sum() / 6),
                    "annual_residual_renewable_curtailment_mwh": curtailed_annual,
                })

    result = pd.DataFrame(records)
    assert len(result) == 12
    reference = result.loc[
        (result["price_scenario"] == "lecturer_original")
        & (result["residual_demand_interpretation"] == "original_constructed_residual")
        & (result["solar_mwp"] == 0)
    ].iloc[0]
    assert np.isclose(reference["annual_incremental_net_gbp"],
                      15104796.672290206, rtol=0, atol=2.0), (
        "The original lecturer-price baseline did not reproduce", reference
    )

    # Note: compare solar gain within each residual interpretation, not across
    # different electricity-service baselines.
    base0 = result.loc[result.solar_mwp == 0, [
        "price_scenario", "residual_demand_interpretation", "annual_incremental_net_gbp"
    ]].rename(columns={"annual_incremental_net_gbp": "net_at_zero_solar_gbp"})
    result = result.merge(base0, on=["price_scenario", "residual_demand_interpretation"],
                          how="left", validate="many_to_one")
    result["extra_solar_net_benefit_gbp"] = (
        result["annual_incremental_net_gbp"] - result["net_at_zero_solar_gbp"]
    )
    path = OUT / "wind_inclusion_investment_sensitivity.csv"
    result.to_csv(path, index=False)
    display = result[["price_scenario", "residual_demand_interpretation", "solar_mwp",
                      "electrolyser_mw", "annual_incremental_net_gbp",
                      "extra_solar_net_benefit_gbp", "annual_demand_mwh"]].copy()
    for col in ["annual_incremental_net_gbp", "extra_solar_net_benefit_gbp"]:
        display[col] = display[col] / 1_000_000
    display = display.rename(columns={
        "annual_incremental_net_gbp": "annual_net_gbp_million",
        "extra_solar_net_benefit_gbp": "solar_gain_gbp_million",
        "annual_demand_mwh": "annual_residual_demand_mwh"
    })
    print("\n===== WIND INCLUSION INVESTMENT SENSITIVITY =====")
    print(display.round(3).to_string(index=False))
    print(f"\nSaved: {path}")
    print("ORIGINAL LECTURER BASELINE REPRODUCED: PASSED")
    print("WIND INCLUSION SENSITIVITY: COMPLETED")
    print("Conditional sensitivity ONLY: the data do not prove inclusion/exclusion.")


if __name__ == "__main__":
    main()
