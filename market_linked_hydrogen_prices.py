
from pathlib import Path

import numpy as np
import pandas as pd

from tier2a_model import load_data, ModelConfig

BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "output"
OUTPUT.mkdir(exist_ok=True)

# Load our validated project data
df = load_data()
config = ModelConfig()

# ==========================================
# 1. MONTHLY ELECTRICITY PRICE INDEX
# ==========================================

price_col = "avg_price_£_per_MWh"

month = df["date"].dt.to_period("M")

monthly_prices = df.groupby(
    month
)[price_col].transform("mean")

# Initial assumption: monthly index must be positive
assert (monthly_prices > 0).all(), (
    "A monthly price is non-positive; "
    "review the index before proceeding."
)

# ==========================================
# 2. MARKET-LINKED HYDROGEN PRICE
# ==========================================

reference_price = config.hydrogen_price_per_kg

# Day-weighted reference ensures the average
# over all 2192 days equals £9.50/kg.

reference_electricity_price = monthly_prices.mean()

df["hydrogen_price_fixed"] = reference_price

df["hydrogen_price_market_linked"] = (
    reference_price
    * monthly_prices
    / reference_electricity_price
)

# ==========================================
# 3. VALIDATION
# ==========================================

assert np.isclose(
    df["hydrogen_price_market_linked"].mean(),
    9.50,
    atol=1e-8
)

assert np.isfinite(
    df["hydrogen_price_market_linked"]
).all()

# ==========================================
# 4. ANNUAL HYDROGEN PRICE SUMMARY
# ==========================================

df["year"] = df["date"].dt.year

annual = df.groupby("year")[
    [
        "hydrogen_price_fixed",
        "hydrogen_price_market_linked"
    ]
].mean()

print("===== HYDROGEN PRICE SIMULATION =====")

print(
    "Fixed hydrogen price:",
    reference_price
)

print(
    "Market-linked average:",
    round(
        df["hydrogen_price_market_linked"].mean(),
        4
    )
)

print(
    "Minimum market-linked price:",
    round(
        df["hydrogen_price_market_linked"].min(),
        2
    )
)

print(
    "Maximum market-linked price:",
    round(
        df["hydrogen_price_market_linked"].max(),
        2
    )
)

print("\n===== ANNUAL PRICE COMPARISON =====")
print(annual.round(2).to_string())

# Save full daily scenario for Xpress
df[
    [
        "date",
        "hydrogen_price_fixed",
        "hydrogen_price_market_linked"
    ]
].to_csv(
    OUTPUT / "market_linked_hydrogen_prices.csv",
    index=False
)

print("\nHYDROGEN PRICE VALIDATION: PASSED")
