
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import xpress as xp


# ==================================================
# STEP 1: CENTRAL MODEL CONFIGURATION
# ==================================================

@dataclass
class ModelConfig:
    tier: str = "2A"
    mode: str = "demand_first"

    # New solar generation (MWp)
    solar_mwp: float = 0.0
    
    solar_capex_gbp_per_mwp: float = 659_000.0
    solar_opex_gbp_per_mwp_year: float = 9_300.0
    solar_lifetime_years: int = 38


    # Hydrogen assumptions
    hydrogen_price_per_kg: float = 9.50
    hydrogen_offtake_tonnes: float = 5000.0
    hydrogen_kwh_per_kg: float = 55.9

    # Financial assumptions
    discount_rate: float = 0.05


    # Battery assumptions
    battery_duration_hours: float = 2.0
    battery_roundtrip_efficiency: float = 0.90
    battery_usable_fraction: float = 0.60
    battery_capex_eur_per_mwh: float = 288_000.0
    battery_eur_to_gbp: float = 0.85
    battery_lifetime_years: int = 20
    battery_fixed_opex_share: float = 0.0


# ==================================================
# STEP 2: LOAD VALIDATED ENERGY DATA
# ==================================================

BASE = Path(__file__).resolve().parent

DATA_FILE = (
    BASE
    / "cleaned_data"
    / "tier2_model_inputs_2020_2025.csv"
)

def load_data():
    df = pd.read_csv(
        DATA_FILE,
        parse_dates=["date"]
    )

    df = df.sort_values("date").reset_index(drop=True)

    assert len(df) == 2192, "Unexpected number of days"

    assert df["date"].diff().dropna().eq(
        pd.Timedelta(days=1)
    ).all(), "Dates are not consecutive"

    assert not df[
        [
            "wind_available_mwh",
            "residual_demand_mwh",
            "solar_mwh_per_mwp",
            "avg_price_£_per_MWh"
        ]
    ].isna().any().any(), "Missing model inputs"

    return df


# ==================================================
# STEP 3: VALIDATE OUR EXISTING BASELINE
# ==================================================

def calculate_baseline(df):
    wind = df["wind_available_mwh"].to_numpy()
    demand = df["residual_demand_mwh"].to_numpy()
    price = df["avg_price_£_per_MWh"].to_numpy()

    served = np.minimum(wind, demand)
    surplus = np.maximum(wind - served, 0.0)

    annual_value = np.sum(served * price) / 6

    return {
        "annual_value": annual_value,
        "total_served_mwh": served.sum(),
        "total_surplus_mwh": surplus.sum()
    }


# ==================================================
# STEP 4: FIRST XPRESS OPTIMISATION - HYDROGEN
# ==================================================

def solve_hydrogen_only(df, config):

    wind = df["wind_available_mwh"].to_numpy()
    demand = df["residual_demand_mwh"].to_numpy()

    surplus = np.maximum(wind - demand, 0.0)

    years = df["date"].dt.year.to_numpy()
    unique_years = np.unique(years)
    n_years = len(unique_years)

    # Hydrogen investment economics
    capex_per_mw = 2_010_000
    fixed_opex_share = 0.0275
    variable_opex_per_kg = 0.003114423 * 39.4
    lifetime = 25
    r = config.discount_rate

    crf = r * (1 + r)**lifetime / (
        (1 + r)**lifetime - 1
    )

    annual_cost_per_mw = capex_per_mw * (
        crf + fixed_opex_share
    )

    net_h2_value_per_mwh = (
        config.hydrogen_price_per_kg
        - variable_opex_per_kg
    ) * 1000 / config.hydrogen_kwh_per_kg

    # Create the Xpress optimisation problem
    p = xp.problem(name="hydrogen_demand_first")
    p.controls.outputlog = 0

    # Investment decision: electrolyser capacity (MW)
    H = p.addVariable(
        lb=0,
        name="electrolyser_MW"
    )

    # Daily hydrogen electricity consumption (MWh)
    h2 = [
        p.addVariable(
            lb=0,
            ub=float(surplus[t]),
            name=f"hydrogen_day_{t}"
        )
        for t in range(len(df))
    ]

    # Electrolyser capacity constraint
    p.addConstraint(
        h2[t] <= 24 * H
        for t in range(len(df))
    )

    # Annual hydrogen offtake limits
    for year in unique_years:
        indices = np.where(years == year)[0]

        p.addConstraint(
            xp.Sum(h2[t] for t in indices)
            <= config.hydrogen_offtake_tonnes
            * config.hydrogen_kwh_per_kg
        )

    # Maximise average annual incremental value
    p.setObjective(
        net_h2_value_per_mwh
        * xp.Sum(h2) / n_years
        - annual_cost_per_mw * H,
        sense=xp.maximize
    )

    p.optimize()

    status = p.getProbStatusString()
    print("Xpress solver status:", status)

    if "optimal" not in status.lower():
        raise RuntimeError(
            f"Xpress did not confirm optimality: {status}"
        )

    capacity = float(p.getSolution(H))
    daily_h2 = np.array(p.getSolution(h2))

    # Validate physical and commercial limits
    assert np.all(
        daily_h2 <= surplus + 1e-4
    )

    assert np.all(
        daily_h2 <= 24 * capacity + 1e-4
    )

    for year in unique_years:
        annual_tonnes = (
            daily_h2[years == year].sum()
            / config.hydrogen_kwh_per_kg
        )
        assert (
            annual_tonnes
            <= config.hydrogen_offtake_tonnes + 1e-4
        )

    incremental = float(p.getObjVal())


    print("\n===== ANNUAL HYDROGEN PRODUCTION =====")

    for year in unique_years:
        annual_tonnes = (
            daily_h2[years == year].sum()
            / config.hydrogen_kwh_per_kg
        )

        print(
            f"{year}: {annual_tonnes:,.2f} tonnes "
            f"(limit: {config.hydrogen_offtake_tonnes:,.0f})"
        )


    return {
        "electrolyser_mw": capacity,
        "hydrogen_tonnes_per_year": (
            daily_h2.sum()
            / config.hydrogen_kwh_per_kg
            / n_years
        ),
        "annual_incremental_value": incremental
    }



# ==================================================
# STEP 5: BATTERY INVESTMENT COSTS
# ==================================================

def calculate_battery_costs(config):

    capex_per_mw = (
        config.battery_duration_hours
        * config.battery_capex_eur_per_mwh
        * config.battery_eur_to_gbp
    )

    r = config.discount_rate
    n = config.battery_lifetime_years

    crf = r * (1 + r)**n / ((1 + r)**n - 1)

    annual_cost_per_mw = capex_per_mw * (
        crf + config.battery_fixed_opex_share
    )

    return capex_per_mw, annual_cost_per_mw


# ==================================================
# STEP 6: SOLAR INVESTMENT COSTS
# ==================================================

def calculate_solar_costs(config):

    r = config.discount_rate
    n = config.solar_lifetime_years

    crf = r * (1 + r)**n / ((1 + r)**n - 1)

    annual_cost_per_mwp = (
        config.solar_capex_gbp_per_mwp * crf
        + config.solar_opex_gbp_per_mwp_year
    )

    return annual_cost_per_mwp


# ==================================================
# MAIN PROGRAM
# ==================================================

if __name__ == "__main__":

    config = ModelConfig()
    data = load_data()
    baseline = calculate_baseline(data)

    print("===== TIER 2A PROJECT =====")
    print("Mode:", config.mode)
    print("Tier:", config.tier)
    print("Days loaded:", len(data))

    print(
        "Average annual baseline: GBP",
        round(baseline["annual_value"], 2)
    )

    print(
        "Total surplus MWh:",
        round(baseline["total_surplus_mwh"], 2)
    )

    assert np.isclose(
        baseline["annual_value"],
        115611151.06,
        atol=0.10
    ), "Baseline does not match previous validation"

    print("BASELINE VALIDATION: PASSED")

    # Hydrogen optimisation
    result = solve_hydrogen_only(data, config)

    print("\n===== HYDROGEN INVESTMENT =====")
    print(
        "Optimal electrolyser MW:",
        round(result["electrolyser_mw"], 2)
    )
    print(
        "Average hydrogen tonnes/year:",
        round(result["hydrogen_tonnes_per_year"], 2)
    )
    print(
        "Annual incremental GBP:",
        round(result["annual_incremental_value"], 2)
    )
    print(
        "Annual total modelled GBP:",
        round(
            baseline["annual_value"]
            + result["annual_incremental_value"], 2
        )
    )

    # Battery cost validation
    battery_capex, battery_annual = calculate_battery_costs(config)

    print("\n===== BATTERY COST CHECK =====")
    print("CAPEX per MW: GBP", round(battery_capex, 2))
    print("Annual cost per MW: GBP", round(battery_annual, 2))
    print(
        "Annual cost of 20 MW: GBP",
        round(battery_annual * 20, 2)
    )

    assert np.isclose(
        battery_annual * 20,
        785735.41,
        atol=0.01
    )

    print("BATTERY COST VALIDATION: PASSED")
    
    
    
    # Solar input and cost validation
    solar_profile = data["solar_mwh_per_mwp"].to_numpy()

    assert np.all(np.isfinite(solar_profile))
    assert np.all(solar_profile >= 0)

    solar_cost = calculate_solar_costs(config)

    test_solar_mwp = 60.1

    annual_generation = (
        test_solar_mwp * solar_profile.sum() / 6
    )

    print("\n===== SOLAR INPUT CHECK =====")
    print("Solar test capacity MWp:", test_solar_mwp)
    print(
        "Average annual solar generation MWh:",
        round(annual_generation, 2)
    )
    print(
        "Annual cost per MWp GBP:",
        round(solar_cost, 2)
    )
    print(
        "Annual cost of test solar farm GBP:",
        round(solar_cost * test_solar_mwp, 2)
    )

    print("SOLAR INPUT VALIDATION: PASSED")
