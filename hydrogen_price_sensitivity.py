
from pathlib import Path

import pandas as pd

from tier2a_model import (
    ModelConfig,
    load_data,
    calculate_baseline,
)

from joint_with_solar import solve_joint


# Load validated project data
df = load_data()
baseline = calculate_baseline(df)

# Hydrogen selling-price scenarios (£/kg)
hydrogen_prices = [3.0, 5.0, 6.0, 7.5, 9.5, 12.0]

results = []

print("===== HYDROGEN PRICE SENSITIVITY =====")

for price in hydrogen_prices:

    config = ModelConfig()
    config.solar_mwp = 0.0
    config.hydrogen_price_per_kg = price
    config.hydrogen_offtake_tonnes = 5000.0

    print(f"\nTesting hydrogen price: £{price:.2f}/kg")

    solution = solve_joint(df, config)

    results.append({
        "hydrogen_price_gbp_per_kg": price,
        "electrolyser_mw": solution["H"],
        "battery_mw": solution["B"],
        "hydrogen_tonnes_per_year": solution["hydrogen_tonnes"],
        "annual_incremental_gbp": solution["incremental"],
        "annual_total_gbp": (
            baseline["annual_value"]
            + solution["incremental"]
        ),
    })

results_df = pd.DataFrame(results)

# Save results
OUTPUT = Path(__file__).resolve().parent / "output"
OUTPUT.mkdir(exist_ok=True)

results_df.to_csv(
    OUTPUT / "hydrogen_price_sensitivity.csv",
    index=False
)

print("\n===== SENSITIVITY SUMMARY =====")

print(
    results_df.round(2).to_string(index=False)
)

# Check that we reproduce the validated base case
base = results_df.loc[
    results_df["hydrogen_price_gbp_per_kg"] == 9.5
].iloc[0]

assert abs(
    base["annual_total_gbp"] - 130715947.73
) < 1.0, "Base case does not match!"

print("\nBASE CASE REPRODUCED: PASSED")
print("HYDROGEN PRICE SENSITIVITY: COMPLETED")
