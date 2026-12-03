
from pathlib import Path

import numpy as np
import pandas as pd

from tier2a_model import ModelConfig, load_data
from joint_with_solar import solve_joint
from market_dispatch_model import solve_market


BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "output"
OUTPUT.mkdir(exist_ok=True)

PRICE_COL = "avg_price_£_per_MWh"

# ==========================================
# 1. RECONSTRUCT VALIDATED OFGEM PRICE CASE
# ==========================================

df = load_data()

monthly = pd.read_csv(
    OUTPUT / "electricity_monthly_comparison.csv",
    parse_dates=["month"]
)

monthly["period"] = monthly["month"].dt.to_period("M")

monthly["factor"] = (
    monthly["ofgem_price"]
    / monthly["lecturer_price"]
)

factors = monthly.set_index("period")["factor"]

daily_factors = df["date"].dt.to_period("M").map(
    factors
)

assert daily_factors.notna().all()

df[PRICE_COL] *= daily_factors.to_numpy()

assert np.isclose(
    df[PRICE_COL].mean(),
    105.60,
    atol=0.05
)

print("OFGEM PRICE VALIDATION: PASSED")


# ==========================================
# 2. DEVELOPMENT-SCALE BENCHMARKS
# ==========================================

# Illustrative model MWp values informed by
# published Scottish project MW capacities.
# These are NOT verified site-specific limits.

solar_sizes = [0.0, 20.0, 50.0, 98.0]

records = []

print("\n===== SCOTTISH SOLAR BENCHMARK TEST =====")


# ==========================================
# 3. RUN BOTH DISPATCH APPROACHES
# ==========================================

for solar_mwp in solar_sizes:

    for mode in ["demand_first", "market"]:

        cfg = ModelConfig()

        cfg.solar_mwp = solar_mwp
        cfg.hydrogen_price_per_kg = 9.50
        cfg.hydrogen_offtake_tonnes = 5000.0

        print(
            f"\nMode: {mode} | "
            f"Solar: {solar_mwp} MWp"
        )

        if mode == "demand_first":

            # Original demand-first formulation,
            # without a grid export limit.
            sol = solve_joint(df, cfg)

            H = sol["H"]
            B = sol["B"]
            annual_value = sol["incremental"]

            scenario = "demand_first_uncapped"

        else:

            # Illustrative DAILY grid export limit
            sol = solve_market(
                df,
                cfg,
                grid_export_mw=1125.0
            )

            H = sol["H"]
            B = sol["B"]

            annual_value = sol[
                "annual_incremental_gbp"
            ]

            scenario = "market_grid_1125"

        solar_capex = (
            solar_mwp
            * cfg.solar_capex_gbp_per_mwp
        )

        hydrogen_capex = H * 2_010_000.0

        battery_capex = (
            B
            * cfg.battery_duration_hours
            * cfg.battery_capex_eur_per_mwh
            * cfg.battery_eur_to_gbp
        )

        total_capex = (
            solar_capex
            + hydrogen_capex
            + battery_capex
        )

        records.append({
            "scenario": scenario,
            "solar_mwp": solar_mwp,
            "electrolyser_mw": H,
            "battery_mw": B,
            "total_capex_gbp": total_capex,
            "annual_incremental_gbp": annual_value,
        })


# ==========================================
# 4. COMPARE AGAINST ZERO-NEW-SOLAR
# ==========================================

results = pd.DataFrame(records)

zero_solar = (
    results[results["solar_mwp"] == 0]
    .set_index("scenario")[
        "annual_incremental_gbp"
    ]
)

results["solar_net_gain_gbp"] = (
    results["annual_incremental_gbp"]
    - results["scenario"].map(zero_solar)
)

# Reproduce both validated Ofgem benchmarks

df_zero = results[
    results["solar_mwp"] == 0
]

demand_zero = df_zero[
    df_zero["scenario"]
    == "demand_first_uncapped"
].iloc[0]

market_zero = df_zero[
    df_zero["scenario"]
    == "market_grid_1125"
].iloc[0]

assert np.isclose(
    demand_zero["annual_incremental_gbp"],
    15104796.67,
    atol=1.0
)

assert np.isclose(
    market_zero["annual_incremental_gbp"],
    15393971.42,
    atol=1.0
)

results.to_csv(
    OUTPUT / "scottish_solar_benchmark_test.csv",
    index=False
)

print("\n===== BENCHMARK RESULTS =====")

display = results[
    [
        "scenario",
        "solar_mwp",
        "electrolyser_mw",
        "battery_mw",
        "total_capex_gbp",
        "solar_net_gain_gbp",
    ]
].copy()

display["total_capex_gbp"] /= 1e6
display["solar_net_gain_gbp"] /= 1e6

display = display.rename(columns={
    "total_capex_gbp": "capex_million",
    "solar_net_gain_gbp": "solar_gain_million",
})

print(display.round(3).to_string(index=False))

print("\nVALIDATED BASE CASES: REPRODUCED")
print("SCOTTISH SOLAR BENCHMARK TEST: COMPLETED")

