from pathlib import Path
import pandas as pd

BASE = Path(__file__).resolve().parent
OUT = BASE / "output"

# Use the aligned dataset, retaining the raw input files unchanged.
df = pd.read_csv(OUT / "energy_system_aligned_2020_2025.csv", parse_dates=["date"])
fuel = pd.read_csv(BASE / "data_inputs" / "daily_generation_by_fuel.csv", parse_dates=["date"])

# Identify suspicious multi-fuel zero days; don't treat a single fuel zero as an error.
fuel_table = fuel.pivot(index="date", columns="psrType", values="MW")
key_fuels = [
    "Biomass", "Fossil Gas", "Nuclear", "Other",
    "Hydro Run-of-river and poundage"
]
suspect_dates = fuel_table.index[fuel_table[key_fuels].eq(0).all(axis=1)]

# Explicit data-quality flags for a reproducible audit.
df["demand_outlier_flag"] = (
    df["date"].eq(pd.Timestamp("2022-08-02")) & df["demand"].eq(636)
)
df["demand_imputed"] = df["demand"].isna() | df["demand"].le(0) | df["demand_outlier_flag"]
df["total_MW_suspect_flag"] = df["date"].isin(suspect_dates)
df["total_MW_imputed"] = (
    df["total_MW"].isna() | df["total_MW"].le(0) | df["total_MW_suspect_flag"]
)
df["wind_farm_MW_imputed"] = df["wind_farm_MW"].isna()

# Missing and flagged observations are excluded from their own replacement means.
df.loc[df["demand_imputed"], "demand"] = float("nan")
df.loc[df["total_MW_imputed"], "total_MW"] = float("nan")
# IMPORTANT: preserve zero wind output. Only fill genuinely missing wind observations.

months = df["date"].dt.to_period("M")
for column in ["demand", "total_MW", "wind_farm_MW"]:
    monthly_mean = df.groupby(months)[column].transform("mean")
    df[column] = df[column].fillna(monthly_mean)

# If an entire month is invalid, use the same calendar month from other years.
still_missing = df["total_MW"].isna()
seasonal_mean = df.groupby(df["date"].dt.month)["total_MW"].transform("mean")
df.loc[still_missing, "total_MW"] = seasonal_mean[still_missing]
df["total_MW_seasonal_imputed"] = still_missing

print("\nCLEANING AUDIT — 2020–2025")
print("Days:", len(df))
print("Demand outliers flagged:", int(df["demand_outlier_flag"].sum()))
print("Demand days imputed:", int(df["demand_imputed"].sum()))
print("Suspicious fuel-zero days flagged:", int(df["total_MW_suspect_flag"].sum()))
print("Total-generation days imputed:", int(df["total_MW_imputed"].sum()))
print("Seasonal fallback days:", int(df["total_MW_seasonal_imputed"].sum()))
print("Original wind zero days preserved:", int((df["wind_farm_MW"] == 0).sum()))
print("Wind days imputed:", int(df["wind_farm_MW_imputed"].sum()))
print("Remaining numeric missing values:")
print(df[["demand", "total_MW", "wind_farm_MW", "solar_mwh_per_mwp"]].isna().sum())
print("Corrected demand for 2022-08-02:",
      round(df.loc[df["date"].eq("2022-08-02"), "demand"].iloc[0], 2), "MW")
assert df[["demand", "total_MW", "wind_farm_MW", "solar_mwh_per_mwp"]].notna().all().all()
assert df["date"].is_unique

output_file = OUT / "energy_system_clean_v2_2020_2025.csv"
df.to_csv(output_file, index=False)
print("Saved:", output_file.name)