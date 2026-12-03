
from pathlib import Path

import numpy as np
import pandas as pd

from tier2a_model import (
    ModelConfig,
    load_data,
    calculate_baseline,
)

from joint_with_solar import solve_joint


# ==========================================
# LOAD VALIDATED DATA
# ==========================================

df = load_data()
baseline = calculate_baseline(df)

# Fixed hydrogen selling price
hydrogen_price = 9.50

# Calculate an effectively unlimited offtake cap
# based on available surplus wind electricity.

surplus = np.maximum(
    df["wind_available_mwh"].to_numpy()
    - df["residual_demand_mwh"].to_numpy(),
    0.0
)

annual_surplus = pd.DataFrame({
    "year": df["date"].dt.year.to_numpy(),
    "surplus_mwh": surplus
}).groupby("year")["surplus_mwh"].sum()

unlimited_cap = (
    annual_surplus.max() / 55.9 + 1.0
)

offtake_scenarios = [
    ("1,000 tonnes", 1000.0),
    ("2,500 tonnes", 2500.0),
    ("5,000 tonnes", 5000.0),
    ("10,000 tonnes", 10000.0),
    ("No commercial cap", unlimited_cap),
]

results = []

print("===== HYDROGEN OFFTAKE SENSITIVITY =====")
print("Hydrogen price: GBP", hydrogen_price)


# ==========================================
# OPTIMISE EACH SCENARIO
# ==========================================

for label, offtake_limit in offtake_scenarios:

    config = ModelConfig()

    config.solar_mwp = 0.0
    config.hydrogen_price_per_kg = hydrogen_price
    config.hydrogen_offtake_tonnes = offtake_limit

    print("\nTesting:", label)

    solution = solve_joint(df, config)

    results.append({
        "scenario": label,
        "offtake_limit_tonnes": offtake_limit,
        "electrolyser_mw": solution["H"],
        "battery_mw": solution["B"],
        "hydrogen_tonnes_per_year": (
            solution["hydrogen_tonnes"]
        ),
        "annual_incremental_gbp": (
            solution["incremental"]
        ),
        "annual_total_gbp": (
            baseline["annual_value"]
            + solution["incremental"]
        )
    })


# ==========================================
# SAVE RESULTS
# ==========================================

results_df = pd.DataFrame(results)

OUTPUT = Path(__file__).resolve().parent / "output"
OUTPUT.mkdir(exist_ok=True)

results_df.to_csv(
    OUTPUT / "hydrogen_offtake_sensitivity.csv",
    index=False
)

print("\n===== OFFTAKE SENSITIVITY SUMMARY =====")

print(
    results_df[
        [
            "scenario",
            "electrolyser_mw",
            "battery_mw",
            "hydrogen_tonnes_per_year",
            "annual_incremental_gbp"
        ]
    ].round(2).to_string(index=False)
)


# ==========================================
# VALIDATE BASE CASE
# ==========================================

base = results_df.loc[
    results_df["scenario"] == "5,000 tonnes"
].iloc[0]

assert np.isclose(
    base["annual_incremental_gbp"],
    15104796.67,
    atol=1.0
)

print("\nBASE CASE REPRODUCED: PASSED")
print("HYDROGEN OFFTAKE SENSITIVITY: COMPLETED")
