
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt

from tier2a_model import load_data


BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "output"
OUTPUT.mkdir(exist_ok=True)

OFGEM_FILE = BASE / "data_inputs" / "ofgem_monthly_prices.csv"


# ==========================================
# 1. LOAD LECTURER DATA
# ==========================================

df = load_data()

lecturer = df[
    ["date", "avg_price_£_per_MWh"]
].copy()

lecturer = lecturer.rename(columns={
    "avg_price_£_per_MWh": "lecturer_price"
})

lecturer["month"] = (
    lecturer["date"]
    .dt.to_period("M")
    .dt.to_timestamp()
)

monthly_lecturer = (
    lecturer.groupby("month", as_index=False)
    ["lecturer_price"].mean()
)


# ==========================================
# 2. LOAD OFGEM DATA
# ==========================================

ofgem_raw = pd.read_csv(OFGEM_FILE)

# The uploaded Ofgem CSV has an unusual
# header for its first (date) column.

ofgem = pd.DataFrame({
    "month": pd.to_datetime(
        ofgem_raw.iloc[:, 0]
    ).dt.to_period("M").dt.to_timestamp(),

    "ofgem_price": pd.to_numeric(
        ofgem_raw["Price"]
    )
})

ofgem = ofgem[
    (ofgem["month"] >= "2020-01-01")
    & (ofgem["month"] <= "2025-12-01")
].copy()

assert len(ofgem) == 72
assert not ofgem["month"].duplicated().any()


# ==========================================
# 3. MATCH MONTHLY PRICES
# ==========================================

comparison = monthly_lecturer.merge(
    ofgem,
    on="month",
    how="left",
    validate="one_to_one"
)

assert len(comparison) == 72
assert comparison["ofgem_price"].notna().all()

comparison["difference"] = (
    comparison["ofgem_price"]
    - comparison["lecturer_price"]
)

comparison["ratio"] = (
    comparison["ofgem_price"]
    / comparison["lecturer_price"]
)

comparison.to_csv(
    OUTPUT / "electricity_monthly_comparison.csv",
    index=False
)


# ==========================================
# 4. ANNUAL COMPARISON
# ==========================================

# Repeat each Ofgem monthly price for
# every corresponding day, so annual
# means use comparable day weighting.

daily_comparison = lecturer.merge(
    ofgem,
    on="month",
    how="left",
    validate="many_to_one"
)

daily_comparison["year"] = (
    daily_comparison["date"].dt.year
)

annual = (
    daily_comparison.groupby("year")[
        ["lecturer_price", "ofgem_price"]
    ].mean()
)

annual["ratio"] = (
    annual["ofgem_price"]
    / annual["lecturer_price"]
)

annual.to_csv(
    OUTPUT / "electricity_annual_comparison.csv"
)

print("===== ANNUAL PRICE COMPARISON =====")
print(annual.round(2).to_string())

print("\n===== OVERALL COMPARISON =====")

print(
    "Lecturer average GBP/MWh:",
    round(daily_comparison["lecturer_price"].mean(), 2)
)

print(
    "Ofgem weighted average GBP/MWh:",
    round(daily_comparison["ofgem_price"].mean(), 2)
)

overall_ratio = (
    daily_comparison["ofgem_price"].mean()
    / daily_comparison["lecturer_price"].mean()
)

print("Overall price ratio:", round(overall_ratio, 3))
print("Matching months:", len(comparison))


# ==========================================
# 5. COMPARISON GRAPH
# ==========================================

fig, ax = plt.subplots(figsize=(10, 5))

ax.plot(
    comparison["month"],
    comparison["lecturer_price"],
    label="Lecturer market-index data",
    linewidth=1.8
)

ax.plot(
    comparison["month"],
    comparison["ofgem_price"],
    label="Ofgem day-ahead baseload",
    linewidth=1.8
)

ax.set_title(
    "Electricity Price Comparison: 2020-2025"
)

ax.set_xlabel("Year")
ax.set_ylabel("Electricity price (£/MWh)")

ax.legend()
ax.grid(True, alpha=0.3)

fig.tight_layout()

fig.savefig(
    OUTPUT / "electricity_price_comparison.png",
    dpi=130
)

fig.savefig(
    OUTPUT / "electricity_price_comparison.svg"
)

plt.close(fig)

print("\nELECTRICITY PRICE COMPARISON: PASSED")
