
import numpy as np
import xpress as xp

from tier2a_model import (
    ModelConfig,
    load_data,
    calculate_battery_costs,
    calculate_solar_costs,
)


def solve_market(df, config, grid_export_mw=None):

    wind = df["wind_available_mwh"].to_numpy(dtype=float)
    demand = df["residual_demand_mwh"].to_numpy(dtype=float)
    solar = df["solar_mwh_per_mwp"].to_numpy(dtype=float)
    price = df["avg_price_£_per_MWh"].to_numpy(dtype=float)

    years = df["date"].dt.year.to_numpy()
    unique_years = np.unique(years)
    n_years = len(unique_years)
    N = len(df)

    # Market allocation does not force energy
    # to meet residual demand before being sold.
    generation = wind + config.solar_mwp * solar

    assert np.all(generation >= 0)
    assert np.all(np.isfinite(price))

    # ==========================================
    # HYDROGEN ECONOMICS
    # ==========================================

    r = config.discount_rate
    h2_crf = r * (1 + r)**25 / ((1 + r)**25 - 1)

    h2_annual_cost_mw = 2_010_000 * (
        h2_crf + 0.0275
    )

    h2_variable_cost_kg = 0.003114423 * 39.4

    if "hydrogen_price_gbp_per_kg" in df.columns:
        h2_prices = df[
            "hydrogen_price_gbp_per_kg"
        ].to_numpy(dtype=float)
    else:
        h2_prices = np.full(
            N, config.hydrogen_price_per_kg
        )

    h2_net_value_mwh = (
        h2_prices - h2_variable_cost_kg
    ) * 1000 / config.hydrogen_kwh_per_kg

    # ==========================================
    # BATTERY AND SOLAR COSTS
    # ==========================================

    _, battery_annual_cost_mw = (
        calculate_battery_costs(config)
    )

    solar_annual_cost = (
        config.solar_mwp
        * calculate_solar_costs(config)
    )

    eta = np.sqrt(
        config.battery_roundtrip_efficiency
    )

    usable_storage_per_mw = (
        config.battery_duration_hours
        * config.battery_usable_fraction
    )

    # ==========================================
    # MARKET BASELINE: NO NEW INVESTMENT
    # ==========================================

    # Existing wind can be sold when prices
    # are positive. Negative-price generation
    # may be curtailed without penalty.

    if grid_export_mw is None:
        baseline_sale = wind.copy()
    else:
        assert grid_export_mw > 0

        baseline_sale = np.minimum(
            wind, 24 * grid_export_mw
        )

    market_baseline = float(
        np.sum(
            baseline_sale * np.maximum(price, 0)
        ) / n_years
    )

    # ==========================================
    # CREATE XPRESS PROBLEM
    # ==========================================

    p = xp.problem(name="market_dispatch")
    p.controls.outputlog = 0

    H = p.addVariable(
        lb=0, name="electrolyser_MW"
    )

    B = p.addVariable(
        lb=0, name="battery_MW"
    )

    sold = [
        p.addVariable(lb=0, name=f"sold_{t}")
        for t in range(N)
    ]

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

    curtailed = [
        p.addVariable(lb=0, name=f"curtailed_{t}")
        for t in range(N)
    ]

    # ==========================================
    # RENEWABLE ENERGY BALANCE
    # ==========================================

    # Each renewable MWh has exactly one use:
    # sell, hydrogen, charge, or curtail.
    # Battery discharge comes from previously
    # stored electricity, not today's generation.

    p.addConstraint(
        sold[t] + h2[t] + charge[t] + curtailed[t]
        == float(generation[t])
        for t in range(N)
    )

    # Electrolyser maximum daily energy use
    p.addConstraint(
        h2[t] <= 24 * H
        for t in range(N)
    )

    # ==========================================
    # BATTERY CONSTRAINTS
    # ==========================================

    p.addConstraint(
        charge[t] <= usable_storage_per_mw * B
        for t in range(N)
    )

    p.addConstraint(
        discharge[t] <= usable_storage_per_mw * B
        for t in range(N)
    )

    p.addConstraint(
        soc[t] <= usable_storage_per_mw * B
        for t in range(N)
    )

    p.addConstraint(
        soc[0] == eta * charge[0]
        - discharge[0] / eta
    )

    p.addConstraint(
        soc[t] == soc[t-1]
        + eta * charge[t]
        - discharge[t] / eta
        for t in range(1, N)
    )

    # Finish with no stored energy above
    # the minimum usable SOC.
    p.addConstraint(soc[-1] == 0)

    # ==========================================
    # HYDROGEN OFFTAKE
    # ==========================================

    for year in unique_years:

        indices = np.where(years == year)[0]

        p.addConstraint(
            xp.Sum(h2[t] for t in indices)
            <= config.hydrogen_offtake_tonnes
            * config.hydrogen_kwh_per_kg
        )

    # ==========================================
    # OPTIONAL GRID EXPORT LIMIT
    # ==========================================

    if grid_export_mw is not None:

        # DAILY aggregate export proxy;
        # not an hourly grid-flow model.
        p.addConstraint(
            sold[t] + discharge[t]
            <= 24 * grid_export_mw
            for t in range(N)
        )

    # ==========================================
    # OBJECTIVE: ANNUAL MARKET VALUE
    # ==========================================

    market_electricity_revenue = xp.Sum(
        float(price[t]) * (sold[t] + discharge[t])
        for t in range(N)
    ) / n_years

    hydrogen_net_revenue = xp.Sum(
        float(h2_net_value_mwh[t]) * h2[t]
        for t in range(N)
    ) / n_years

    p.setObjective(
        market_electricity_revenue
        + hydrogen_net_revenue
        - h2_annual_cost_mw * H
        - battery_annual_cost_mw * B
        - solar_annual_cost,
        sense=xp.maximize
    )

    p.optimize()

    status = p.getProbStatusString()
    print("Xpress status:", status)

    if "optimal" not in status.lower():
        raise RuntimeError(
            f"Market model not optimal: {status}"
        )

    # ==========================================
    # EXTRACT AND VALIDATE SOLUTION
    # ==========================================

    H_result = float(p.getSolution(H))
    B_result = float(p.getSolution(B))

    sold_result = np.array(p.getSolution(sold))
    h2_result = np.array(p.getSolution(h2))
    charge_result = np.array(p.getSolution(charge))
    discharge_result = np.array(
        p.getSolution(discharge)
    )
    soc_result = np.array(p.getSolution(soc))
    curtail_result = np.array(
        p.getSolution(curtailed)
    )

    assert np.allclose(
        sold_result + h2_result
        + charge_result + curtail_result,
        generation,
        atol=1e-4
    )

    assert np.all(curtail_result >= -1e-4)
    assert np.all(sold_result >= -1e-4)

    assert np.all(
        h2_result <= 24 * H_result + 1e-4
    )

    assert np.all(
        soc_result <= (
            usable_storage_per_mw * B_result + 1e-4
        )
    )

    previous_soc = np.r_[0, soc_result[:-1]]

    assert np.allclose(
        soc_result,
        previous_soc + eta * charge_result
        - discharge_result / eta,
        atol=1e-4
    )

    assert abs(soc_result[-1]) < 1e-4

    for year in unique_years:
        tonnes = (
            h2_result[years == year].sum()
            / config.hydrogen_kwh_per_kg
        )

        assert (
            tonnes
            <= config.hydrogen_offtake_tonnes + 1e-4
        )

    if grid_export_mw is not None:
        assert np.all(
            sold_result + discharge_result
            <= 24 * grid_export_mw + 1e-4
        )

    total_annual_value = float(p.getObjVal())

    # Compare against the correct MARKET baseline
    incremental_value = (
        total_annual_value - market_baseline
    )

    if config.solar_mwp == 0:
        assert incremental_value >= -1.0

    return {
        "H": H_result,
        "B": B_result,
        "market_baseline": market_baseline,
        "annual_total_gbp": total_annual_value,
        "annual_incremental_gbp": incremental_value,
        "hydrogen_tonnes_per_year": (
            h2_result.sum()
            / config.hydrogen_kwh_per_kg
            / n_years
        ),
        "export_mwh": (
            sold_result + discharge_result
        ).sum(),
        "curtailed_mwh": curtail_result.sum(),
    }


# ==========================================
# FIRST MARKET-DISPATCH VALIDATION
# ==========================================

if __name__ == "__main__":

    df = load_data()

    config = ModelConfig()
    config.mode = "market"
    config.hydrogen_price_per_kg = 9.50
    config.hydrogen_offtake_tonnes = 5000.0

    print("===== MARKET DISPATCH VALIDATION =====")
    print("Electricity: lecturer prices")
    print("Grid export limit: none")

    for solar_mwp in [0.0, 60.1]:

        config.solar_mwp = solar_mwp

        print(
            f"\n===== SOLAR: {solar_mwp} MWp ====="
        )

        result = solve_market(
            df,
            config,
            grid_export_mw=None
        )

        print(
            "Electrolyser MW:",
            round(result["H"], 2)
        )
        print(
            "Battery MW:",
            round(result["B"], 2)
        )
        print(
            "Hydrogen tonnes/year:",
            round(
                result["hydrogen_tonnes_per_year"], 2
            )
        )
        print(
            "Market baseline GBP/year:",
            round(result["market_baseline"], 2)
        )
        print(
            "Annual incremental GBP:",
            round(result["annual_incremental_gbp"], 2)
        )
        print(
            "Annual total GBP:",
            round(result["annual_total_gbp"], 2)
        )
        print(
            "Six-year curtailment MWh:",
            round(result["curtailed_mwh"], 2)
        )

    print("\nMARKET DISPATCH VALIDATION: PASSED")
