
import numpy as np
import xpress as xp


from tier2a_model import (
    ModelConfig,
    load_data,
    calculate_baseline,
    calculate_battery_costs,
    calculate_solar_costs,
)


def solve_joint(df, config):

    wind = df["wind_available_mwh"].to_numpy()
    demand = df["residual_demand_mwh"].to_numpy()
    price = df["avg_price_£_per_MWh"].to_numpy()


    # Existing wind and new solar generation
    solar_profile = df["solar_mwh_per_mwp"].to_numpy()

    solar_mwp = (
        config.solar_mwp if config.tier == "2A" else 0.0
    )
    assert solar_mwp >= 0

    available = wind + solar_mwp * solar_profile

    # Original wind-only demand allocation
    original_served = np.minimum(wind, demand)

    # Demand-first allocation with new solar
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

    # Annualised investment and operating costs
    solar_annual_cost = (
        solar_mwp * calculate_solar_costs(config)
    )


    # Hydrogen economics
    r = config.discount_rate
    h2_crf = r * (1+r)**25 / ((1+r)**25 - 1)

    h2_cost_per_mw = 2_010_000 * (
        h2_crf + 0.0275
    )

    h2_variable_cost = 0.003114423 * 39.4


    # Use daily hydrogen prices when supplied.
    # Otherwise retain the validated fixed price.

    if "hydrogen_price_gbp_per_kg" in df.columns:
        h2_price_daily = df[
            "hydrogen_price_gbp_per_kg"
        ].to_numpy(dtype=float)
    else:
        h2_price_daily = np.full(
            N, config.hydrogen_price_per_kg
        )

    assert len(h2_price_daily) == N
    assert np.isfinite(h2_price_daily).all()
    assert (h2_price_daily >= 0).all()

    h2_value_per_mwh = (
        h2_price_daily - h2_variable_cost
    ) * 1000 / config.hydrogen_kwh_per_kg


    # Battery economics
    _, battery_cost_per_mw = calculate_battery_costs(config)

    eta = np.sqrt(config.battery_roundtrip_efficiency)

    usable_mwh_per_mw = (
        config.battery_duration_hours
        * config.battery_usable_fraction
    )

    # Create optimisation problem
    p = xp.problem(name="joint_battery_hydrogen")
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

    # Hydrogen annual sales limits
    for year in unique_years:
        indices = np.where(years == year)[0]

        p.addConstraint(
            xp.Sum(h2[t] for t in indices)
            <= config.hydrogen_offtake_tonnes
            * config.hydrogen_kwh_per_kg
        )

    # Average annual incremental financial value

    hydrogen_revenue = xp.Sum(
        float(h2_value_per_mwh[t]) * h2[t]
        for t in range(N)
    ) / n_years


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
        - solar_annual_cost,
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

    # Validation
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
        assert tonnes <= config.hydrogen_offtake_tonnes + 1e-4

    return {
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
        "daily_h2_mwh": h2_result,
    }


if __name__ == "__main__":

    config = ModelConfig()
    config.solar_mwp = 60.1
    print("Solar capacity being tested:", config.solar_mwp, "MWp")
    df = load_data()
    baseline = calculate_baseline(df)

    result = solve_joint(df, config)

    print("\n===== JOINT INVESTMENT RESULTS =====")

    print("Electrolyser MW:", round(result["H"], 2))
    print("Battery MW:", round(result["B"], 2))

    print(
        "Hydrogen tonnes/year:",
        round(result["hydrogen_tonnes"], 2)
    )

    print(
        "Battery charging MWh (six years):",
        round(result["battery_charge_mwh"], 2)
    )

    print(
        "Battery discharge MWh (six years):",
        round(result["battery_discharge_mwh"], 2)
    )

    print(
        "Annual incremental GBP:",
        round(result["incremental"], 2)
    )

    print(
        "Annual total GBP:",
        round(
            baseline["annual_value"] + result["incremental"],
            2
        )
    )

    print("JOINT MODEL VALIDATION: PASSED")

