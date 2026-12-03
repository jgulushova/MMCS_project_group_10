
from pathlib import Path
import pandas as pd

BASE = Path(__file__).resolve().parent

df = pd.read_csv(
    BASE / "output" / "energy_system_clean_v2_2020_2025.csv",
    parse_dates=["date"]
)

# Provisional background-system balance, in reported MW
df["residual_demand_mw"] = (
    df["demand"] - df["total_MW"]
).clip(lower=0)

df["background_surplus_mw"] = (
    df["total_MW"] - df["demand"]
).clip(lower=0)

# Keep client wind and solar separate from historical generation
print("\nTIER 2A — ENERGY BALANCE INPUT CHECK")

print("Days:", len(df))
print("Average residual demand (reported MW):",
      round(df["residual_demand_mw"].mean(), 2))

print("Days with positive residual demand:",
      (df["residual_demand_mw"] > 0).sum())

print("\nExample — 1 January 2020:")
print(df.loc[
    df["date"].eq("2020-01-01"),
    ["date", "demand", "total_MW",
     "residual_demand_mw", "wind_farm_MW",
     "solar_mwh_per_mwp"]
].to_string(index=False))


# Compare planned wind generation with residual demand

df["wind_used_for_demand_mw"] = df[
    ["wind_farm_MW", "residual_demand_mw"]
].min(axis=1)

df["wind_remaining_mw"] = (
    df["wind_farm_MW"] - df["wind_used_for_demand_mw"]
).clip(lower=0)

df["demand_after_wind_mw"] = (
    df["residual_demand_mw"] - df["wind_used_for_demand_mw"]
).clip(lower=0)

print("\nWIND AND RESIDUAL DEMAND CHECK")

print(
    "Days wind exceeds residual demand:",
    (df["wind_remaining_mw"] > 0).sum()
)

print(
    "Average wind remaining (MW):",
    round(df["wind_remaining_mw"].mean(), 2)
)

print(
    "Average residual demand after wind (MW):",
    round(df["demand_after_wind_mw"].mean(), 2)
)

print(
    "Maximum wind remaining (MW):",
    round(df["wind_remaining_mw"].max(), 2)
)


# Prepare consistent inputs for the integrated model

# Load lecturer's historical electricity prices
prices = pd.read_csv(
    BASE / "data_inputs" / "daily_market_index_price.csv",
    parse_dates=["date"]
)

price_col = "avg_price_£_per_MWh"
prices = prices[["date", price_col]]

assert not prices["date"].duplicated().any()

# Match prices to our cleaned system data
df = df.merge(
    prices, on="date", how="left",
    validate="one_to_one"
)

# Document and fill missing prices with same-month averages
df["price_imputed"] = df[price_col].isna()

monthly_prices = df.groupby(
    df["date"].dt.to_period("M")
)[price_col].transform("mean")

df[price_col] = df[price_col].fillna(monthly_prices)

assert df[price_col].notna().all()

# Convert daily average MW to daily energy MWh
df["wind_available_mwh"] = df["wind_farm_MW"] * 24
df["residual_demand_mwh"] = df["residual_demand_mw"] * 24

# Solar is already MWh per MWp — do not multiply by 24

# Save only the inputs needed for the future model
model_inputs = df[[
    "date",
    "wind_available_mwh",
    "residual_demand_mwh",
    "solar_mwh_per_mwp",
    price_col,
    "price_imputed",
    "demand_imputed",
    "total_MW_imputed",
    "total_MW_seasonal_imputed"
]].copy()

model_inputs.to_csv(
    BASE / "output" / "tier2_model_inputs_2020_2025.csv",
    index=False
)

print("\nINTEGRATED MODEL INPUT CHECK")
print("Days:", len(model_inputs))
print("Prices imputed:", df["price_imputed"].sum())
print("Remaining missing values:",
      model_inputs.isna().sum().sum())

print("\nFirst three model input rows:")
print(model_inputs.head(3).to_string(index=False))
