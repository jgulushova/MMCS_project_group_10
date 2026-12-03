"""
Hydrogen contract-risk extension (professor's suggestion after the presentation).

Same demand-first model as joint_with_solar.py, with one change: the yearly
hydrogen limit becomes a delivery promise. Each year the plant may sell at most
the contracted volume, and pays a penalty (GBP per kg) for every kg it fails to
deliver below that volume. Optionally the contracted volume itself becomes a
decision variable, so the model chooses how much hydrogen to promise.

joint_with_solar.py is left untouched; with a zero penalty and a fixed
5,000 t contract this model reproduces its validated baseline exactly.
"""

import numpy as np
import xpress as xp

from tier2a_model import (
    ModelConfig,
    load_data,
    calculate_baseline,
    calculate_battery_costs,
    calculate_solar_costs,
)


def solve_contract(df, config, penalty_per_kg=0.0, optimise_volume=False, max_contract_tonnes=10_000.0):
    """Solve the demand-first investment model with an annual delivery promise.

    penalty_per_kg: GBP paid per kg of hydrogen not delivered below the contract.
    optimise_volume: if True, the contracted tonnes per year is a decision variable
        between 0 and max_contract_tonnes; otherwise it is config.hydrogen_offtake_tonnes.
    """

    if penalty_per_kg < 0 or max_contract_tonnes < 0:
        raise ValueError("Penalty and contract upper bound must be nonnegative")

    # Existing wind and new solar generation
    wind = df["wind_available_mwh"].to_numpy()
    demand = df["residual_demand_mwh"].to_numpy()
    price = df["avg_price_£_per_MWh"].to_numpy()

    
    solar_profile = df["solar_mwh_per_mwp"].to_numpy()

    solar_mwp = (
        config.solar_mwp if config.tier == "2A" else 0.0
    )
    assert solar_mwp >= 0

    available = wind + solar_mwp * solar_profile

    # Original wind-only demand allocation
    original_served = np.minimum(wind, demand)

    # Demand-first allocation: demand is served first, only the surplus is available

    served = np.minimum(available, demand)
    surplus = np.maximum(available - served, 0.0)
    shortfall = np.maximum(demand - served, 0.0)


    years = df["date"].dt.year.to_numpy()
    unique_years = np.unique(years)
    N = len(df)
    n_years = len(unique_years)
    
    
    # Additional electricity value from solar
    solar_direct_value = float(
        np.sum((served - original_served) * price)
        / n_years
    )

    solar_annual_cost = (
        solar_mwp * calculate_solar_costs(config)
    )


    # Hydrogen economics: annualised CAPEX (25 years) plus 2.75% fixed O&M,
    # and the net value of one MWh of electricity turned into hydrogen
    r = config.discount_rate
    h2_crf = r * (1+r)**25 / ((1+r)**25 - 1)

    h2_cost_per_mw = 2_010_000 * (
        h2_crf + 0.0275
    )

    h2_variable_cost = 0.003114423 * 39.4

    h2_value_per_mwh = (
        config.hydrogen_price_per_kg
        - h2_variable_cost
    ) * 1000 / config.hydrogen_kwh_per_kg

    # Battery economics
    _, battery_cost_per_mw = calculate_battery_costs(config)

    eta = np.sqrt(config.battery_roundtrip_efficiency)

    usable_mwh_per_mw = (
        config.battery_duration_hours
        * config.battery_usable_fraction
    )

    # Create optimisation problem
    p = xp.problem(name="hydrogen_contract")
    p.controls.outputlog = 0

    H = p.addVariable(lb=0, name="electrolyser_MW")
    B = p.addVariable(lb=0, name="battery_MW")

    h2 = [
        p.addVariable(lb=0, name=f"h2_{t}")
        for t in range(N)
    ]

    charge = [
        p.addVariable(lb=0, name=f"charge_{t}")
        for t in range(N)
    ]

    discharge = [
        p.addVariable(lb=0, name=f"discharge_{t}")
        for t in range(N)
    ]

    soc = [
        p.addVariable(lb=0, name=f"soc_{t}")
        for t in range(N)
    ]

    # Shared surplus and capacity constraints
    p.addConstraint(
        h2[t] + charge[t] <= float(surplus[t])
        for t in range(N)
    )

    p.addConstraint(
        h2[t] <= 24 * H
        for t in range(N)
    )

    p.addConstraint(
        charge[t] <= usable_mwh_per_mw * B
        for t in range(N)
    )

    p.addConstraint(
        discharge[t] <= usable_mwh_per_mw * B
        for t in range(N)
    )

    p.addConstraint(
        discharge[t] <= float(shortfall[t])
        for t in range(N)
    )

    p.addConstraint(
        soc[t] <= usable_mwh_per_mw * B
        for t in range(N)
    )

    # Battery state of charge, chronological
    p.addConstraint(
        soc[0] == eta * charge[0] - discharge[0] / eta
    )

    p.addConstraint(
        soc[t] == soc[t-1] + eta * charge[t]
        - discharge[t] / eta
        for t in range(1, N)
    )

    # No free energy at the end
    p.addConstraint(soc[N-1] == 0)

    # Contracted volume (tonnes/year): fixed at 5,000 t or chosen by the model.
    # For each year: delivered <= contract, and delivered + shortfall >= contract.
    # Electricity (MWh) = tonnes * 55.9, since 55.9 kWh/kg = 55.9 MWh/t.
    contract_volume = (
        p.addVariable(lb=0, ub=max_contract_tonnes, name="contract_tonnes")
        if optimise_volume else float(config.hydrogen_offtake_tonnes)
    )
    shortfall_variables = {}
    for year in unique_years:
        indices = np.where(years == year)[0]
        annual_hydrogen = xp.Sum(h2[t] for t in indices)
        p.addConstraint(annual_hydrogen <= contract_volume * config.hydrogen_kwh_per_kg)
        shortfall_variables[int(year)] = p.addVariable(lb=0, name=f"shortfall_{year}")
        p.addConstraint(
            annual_hydrogen + shortfall_variables[int(year)] * config.hydrogen_kwh_per_kg
            >= contract_volume * config.hydrogen_kwh_per_kg
        )

    # Average annual penalty: GBP/kg * 1,000 kg/t * shortfall tonnes / years
    penalty_cost = (
        1000.0 * penalty_per_kg * xp.Sum(shortfall_variables[year] for year in sorted(shortfall_variables)) / n_years
    )

    # Average annual incremental financial value, net of the penalty
    hydrogen_revenue = (
        h2_value_per_mwh * xp.Sum(h2) / n_years
    )

    battery_revenue = xp.Sum(
        float(price[t]) * discharge[t]
        for t in range(N)
    ) / n_years

    
    p.setObjective(
        hydrogen_revenue
        + battery_revenue
        + solar_direct_value
        - h2_cost_per_mw * H
        - battery_cost_per_mw * B
        - solar_annual_cost
        - penalty_cost,
        sense=xp.maximize
    )


    p.optimize()

    status = p.getProbStatusString()
    print("Xpress status:", status)

    if "optimal" not in status.lower():
        raise RuntimeError(f"Solver failed: {status}")

    h2_result = np.array(p.getSolution(h2))
    charge_result = np.array(p.getSolution(charge))
    discharge_result = np.array(p.getSolution(discharge))
    soc_result = np.array(p.getSolution(soc))

    H_result = float(p.getSolution(H))
    B_result = float(p.getSolution(B))

    # Recompute delivery and shortfall by year from the solution
    selected_contract = float(p.getSolution(contract_volume)) if optimise_volume else float(contract_volume)
    delivery_by_year = {
        int(year): float(h2_result[years == year].sum() / config.hydrogen_kwh_per_kg)
        for year in unique_years
    }
    shortfall_by_year = {
        year: max(0.0, selected_contract - delivered)
        for year, delivered in delivery_by_year.items()
    }
    avg_shortfall = float(sum(shortfall_by_year.values()) / n_years)
    annual_penalty = float(1000.0 * penalty_per_kg * avg_shortfall)
    # With a positive penalty the shortfall variables must equal the true shortfall
    if penalty_per_kg > 0:
        for year in unique_years:
            y = int(year)
            assert abs(float(p.getSolution(shortfall_variables[y])) - shortfall_by_year[y]) < 1e-3

    # Validation of physical and commercial limits
    assert np.all(
        h2_result + charge_result <= surplus + 1e-4
    )

    assert np.all(
        discharge_result <= shortfall + 1e-4
    )

    assert np.all(soc_result >= -1e-4)

    assert np.all(
        soc_result <= usable_mwh_per_mw * B_result + 1e-4
    )

    soc_previous = np.r_[0.0, soc_result[:-1]]
    soc_expected = (
        soc_previous
        + eta * charge_result
        - discharge_result / eta
    )

    assert np.allclose(
        soc_result, soc_expected, atol=1e-4
    )

    assert abs(soc_result[-1]) <= 1e-4

    for year in unique_years:
        tonnes = (
            h2_result[years == year].sum()
            / config.hydrogen_kwh_per_kg
        )
        assert tonnes <= selected_contract + 1e-4

    return {
        "contract_tonnes": selected_contract,
        "penalty_gbp_per_kg": float(penalty_per_kg),
        "annual_penalty_gbp": annual_penalty,
        "average_shortfall_tonnes": avg_shortfall,
        "worst_year_shortfall_tonnes": max(shortfall_by_year.values()),
        "delivery_tonnes_by_year": delivery_by_year,
        "shortfall_tonnes_by_year": shortfall_by_year,
        "H": H_result,
        "B": B_result,
        "incremental": float(p.getObjVal()),
        "hydrogen_tonnes": (
            h2_result.sum()
            / config.hydrogen_kwh_per_kg
            / n_years
        ),
        "battery_charge_mwh": charge_result.sum(),
        "battery_discharge_mwh": discharge_result.sum(),
    }

