
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "output"

# Load validated optimisation results
annual = pd.read_csv(
    OUTPUT / "hydrogen_annual_market_linked_comparison.csv"
)

summary = pd.read_csv(
    OUTPUT / "hydrogen_price_timing_comparison.csv"
)

# ==========================================
# HYDROGEN FINANCIAL ASSUMPTIONS
# ==========================================

discount_rate = 0.05
lifetime = 25

capex_per_mw = 2_010_000
fixed_opex_share = 0.0275

variable_opex_per_kg = 0.003114423 * 39.4

crf = (
    discount_rate * (1 + discount_rate)**lifetime
    / ((1 + discount_rate)**lifetime - 1)
)

annual_cost_per_mw = capex_per_mw * (
    crf + fixed_opex_share
)

# ==========================================
# ADD INVESTMENT CAPACITY
# ==========================================

annual = annual.merge(
    summary[
        [
            "scenario",
            "electrolyser_mw",
            "annual_incremental_gbp",
        ]
    ],
    on="scenario",
    how="left",
    validate="many_to_one"
)

# ==========================================
# CALCULATE ANNUAL NET CONTRIBUTION
# ==========================================

annual["variable_cost_gbp"] = (
    annual["hydrogen_tonnes"]
    * 1000
    * variable_opex_per_kg
)

annual["annual_fixed_cost_gbp"] = (
    annual["electrolyser_mw"]
    * annual_cost_per_mw
)

annual["annual_net_gbp"] = (
    annual["gross_hydrogen_revenue_gbp"]
    - annual["variable_cost_gbp"]
    - annual["annual_fixed_cost_gbp"]
)

# ==========================================
# VALIDATE AGAINST XPRESS OBJECTIVE
# ==========================================

for scenario, group in annual.groupby("scenario"):

    computed = group["annual_net_gbp"].mean()
    xpress_value = group["annual_incremental_gbp"].iloc[0]

    assert np.isclose(
        computed,
        xpress_value,
        atol=2.0
    ), f"Financial validation failed: {scenario}"

    print(f"\nScenario: {scenario}")
    print("Average annual net GBP:", round(computed, 2))
    print("Loss-making years:", (
        group.loc[group["annual_net_gbp"] < 0, "year"]
        .tolist()
    ))

# ==========================================
# SAVE AND REPORT
# ==========================================

annual.to_csv(
    OUTPUT / "hydrogen_annual_net_profitability.csv",
    index=False
)

print("\n===== HYDROGEN ANNUAL PROFITABILITY =====")

print(
    annual[
        [
            "scenario",
            "year",
            "electrolyser_mw",
            "hydrogen_tonnes",
            "annual_net_gbp"
        ]
    ].round(2).to_string(index=False)
)

print("\nXPRESS FINANCIAL RECONCILIATION: PASSED")
print("ANNUAL PROFITABILITY ANALYSIS: COMPLETED")
