
from pathlib import Path

import numpy as np
import pandas as pd

from tier2a_model import (
    ModelConfig,
    load_data,
    calculate_baseline,
)

from joint_market_linked_hydrogen import solve_joint


BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "output"

# ==========================================
# LOAD DATA AND LINKED HYDROGEN PRICES
# ==========================================

df = load_data()

hydrogen_prices = pd.read_csv(
    OUTPUT / "market_linked_hydrogen_prices.csv",
    parse_dates=["date"]
)

assert hydrogen_prices["date"].is_unique

df = df.merge(
    hydrogen_prices[
        ["date", "hydrogen_price_market_linked"]
    ],
    on="date",
    how="left",
    validate="one_to_one"
)

assert len(df) == 2192
assert df["hydrogen_price_market_linked"].notna().all()

# Electricity prices remain unchanged
baseline = calculate_baseline(df)

scenarios = {
    "fixed_9_50": np.full(len(df), 9.50),
    "market_linked": df[
        "hydrogen_price_market_linked"
    ].to_numpy(dtype=float)
}

results = []
annual_records = []

print("===== HYDROGEN PRICE TIMING COMPARISON =====")

# ==========================================
# OPTIMISE BOTH PRICING SCENARIOS
# ==========================================

for scenario_name, prices in scenarios.items():

    case_df = df.copy()

    case_df["hydrogen_price_gbp_per_kg"] = prices

    config = ModelConfig()
    config.tier = "2A"
    config.mode = "demand_first"
    config.solar_mwp = 0.0
    config.hydrogen_offtake_tonnes = 5000.0

    print("\nScenario:", scenario_name)

    result = solve_joint(case_df, config)


    # Calculate daily hydrogen production in kilograms
    hydrogen_kg_daily = (
        np.asarray(result["daily_h2_mwh"])
        * 1000
        / config.hydrogen_kwh_per_kg
    )

    annual_data = pd.DataFrame({
        "year": case_df["date"].dt.year.to_numpy(),
        "hydrogen_kg": hydrogen_kg_daily,
        "gross_revenue_gbp": hydrogen_kg_daily * prices
    })

    for year, group in annual_data.groupby("year"):

        total_kg = group["hydrogen_kg"].sum()
        gross_revenue = group["gross_revenue_gbp"].sum()

        realised_price = (
            gross_revenue / total_kg
            if total_kg > 1e-6
            else np.nan
        )

        annual_records.append({
            "scenario": scenario_name,
            "year": int(year),
            "hydrogen_tonnes": total_kg / 1000,
            "realised_price_gbp_per_kg": realised_price,
            "gross_hydrogen_revenue_gbp": gross_revenue,
        })


    results.append({
        "scenario": scenario_name,
        "average_hydrogen_price": float(
            np.mean(prices)
        ),
        "electrolyser_mw": result["H"],
        "battery_mw": result["B"],
        "hydrogen_tonnes_per_year": (
            result["hydrogen_tonnes"]
        ),
        "annual_incremental_gbp": (
            result["incremental"]
        ),
        "annual_total_gbp": (
            baseline["annual_value"]
            + result["incremental"]
        )
    })


# ==========================================
# REPORT AND VALIDATE
# ==========================================

results_df = pd.DataFrame(results)

fixed = results_df[
    results_df["scenario"] == "fixed_9_50"
].iloc[0]

linked = results_df[
    results_df["scenario"] == "market_linked"
].iloc[0]

assert np.isclose(
    fixed["annual_incremental_gbp"],
    15104796.67,
    atol=1.0
)

assert np.isclose(
    linked["average_hydrogen_price"],
    9.50,
    atol=1e-6
)

results_df.to_csv(
    OUTPUT / "hydrogen_price_timing_comparison.csv",
    index=False
)

print("\n===== PRICING COMPARISON RESULTS =====")

print(
    results_df.round(2).to_string(index=False)
)

difference = (
    linked["annual_incremental_gbp"]
    - fixed["annual_incremental_gbp"]
)

print(
    "\nChange in annual incremental value: GBP",
    round(difference, 2)
)

print("\nFIXED PRICE BASE CASE: REPRODUCED")
print("MARKET-LINKED HYDROGEN COMPARISON: COMPLETED")


annual_results = pd.DataFrame(annual_records)

annual_results.to_csv(
    OUTPUT / "hydrogen_annual_market_linked_comparison.csv",
    index=False
)

print("\n===== ANNUAL HYDROGEN COMPARISON =====")
print(annual_results.round(2).to_string(index=False))

print("\nANNUAL HYDROGEN ANALYSIS: COMPLETED")
