
from pathlib import Path

import numpy as np
import pandas as pd

from tier2a_model import (
    ModelConfig,
    load_data,
    calculate_solar_costs,
)

BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "output"

PRICE_COL = "avg_price_£_per_MWh"

# ==========================================
# 1. LOAD EXISTING MODEL DATA
# ==========================================

df = load_data()

monthly = pd.read_csv(
    OUTPUT / "electricity_monthly_comparison.csv",
    parse_dates=["month"]
)

monthly["period"] = (
    monthly["month"].dt.to_period("M")
)

monthly["factor"] = (
    monthly["ofgem_price"]
    / monthly["lecturer_price"]
)

factors = monthly.set_index("period")["factor"]

daily_factors = df["date"].dt.to_period("M").map(
    factors
)

assert daily_factors.notna().all()

df[PRICE_COL] = (
    df[PRICE_COL].to_numpy()
    * daily_factors.to_numpy()
)

assert np.isclose(
    df[PRICE_COL].mean(), 105.60, atol=0.05
)

benchmark = pd.read_csv(
    OUTPUT / "scottish_solar_benchmark_test.csv"
)

wind = df["wind_available_mwh"].to_numpy()
solar_profile = df["solar_mwh_per_mwp"].to_numpy()
demand = df["residual_demand_mwh"].to_numpy()
price = df[PRICE_COL].to_numpy()

n_years = df["date"].dt.year.nunique()

cfg = ModelConfig()
solar_annual_cost_per_mwp = (
    calculate_solar_costs(cfg)
)

# Illustrative DAILY export limit
grid_daily_mwh = 1125.0 * 24.0

records = []

print("===== INVESTMENT STRATEGY COMPARISON =====")

# ==========================================
# 2. COMPARE INVESTMENT STRATEGIES
# ==========================================

for scenario, group in benchmark.groupby("scenario"):

    zero = group.loc[
        group["solar_mwp"] == 0,
        "annual_incremental_gbp"
    ].iloc[0]

    hydrogen_only = float(zero)

    for _, row in group.iterrows():

        solar_mwp = float(row["solar_mwp"])

        generation = (
            wind + solar_mwp * solar_profile
        )

        solar_annual_cost = (
            solar_mwp
            * solar_annual_cost_per_mwp
        )

        if scenario == "demand_first_uncapped":

            # Solar-only: serve residual demand.
            # No hydrogen or battery investment.
            served_before = np.minimum(
                wind, demand
            )

            served_after = np.minimum(
                generation, demand
            )

            extra_electricity_value = (
                np.sum(
                    (served_after - served_before)
                    * price
                ) / n_years
            )

        elif scenario == "market_grid_1125":

            # Solar-only: sell at positive prices,
            # subject to the DAILY grid limit.
            # No hydrogen or battery investment.
            sold_before = np.minimum(
                wind, grid_daily_mwh
            )

            sold_after = np.minimum(
                generation, grid_daily_mwh
            )

            extra_electricity_value = (
                np.sum(
                    (sold_after - sold_before)
                    * np.maximum(price, 0.0)
                ) / n_years
            )

        else:
            raise ValueError(
                f"Unknown scenario: {scenario}"
            )

        solar_only = (
            extra_electricity_value
            - solar_annual_cost
        )

        joint = float(
            row["annual_incremental_gbp"]
        )

        # Zero investment is feasible,
        # and joint optimisation should be
        # at least as good as solar-only.
        assert joint >= solar_only - 1.0

        if solar_mwp == 0:
            assert np.isclose(
                solar_only, 0.0, atol=1e-5
            )

        records.append({
            "scenario": scenario,
            "solar_mwp": solar_mwp,
            "no_new_investment_gbp": 0.0,
            "solar_only_gbp": solar_only,
            "hydrogen_only_gbp": hydrogen_only,
            "joint_optimised_gbp": joint,
            "joint_vs_hydrogen_only_gbp":
                joint - hydrogen_only,
            "hydrogen_value_over_solar_only_gbp":
                joint - solar_only,
        })


# ==========================================
# 3. SAVE AND DISPLAY
# ==========================================

results = pd.DataFrame(records)

results.to_csv(
    OUTPUT / "investment_strategy_comparison.csv",
    index=False
)

display = results[
    [
        "scenario",
        "solar_mwp",
        "solar_only_gbp",
        "hydrogen_only_gbp",
        "joint_optimised_gbp",
    ]
].copy()

for col in [
    "solar_only_gbp",
    "hydrogen_only_gbp",
    "joint_optimised_gbp",
]:
    display[col] /= 1_000_000

print("\n===== STRATEGY RESULTS (GBP MILLIONS/YEAR) =====")
print(
    display.round(3).to_string(index=False)
)

print("\nSOLAR-ONLY FEASIBILITY CHECK: PASSED")
print("INVESTMENT STRATEGIES: COMPLETED")
