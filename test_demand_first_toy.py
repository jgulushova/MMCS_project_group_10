"""Hand-checkable validation of the existing demand-first joint Xpress model.

Place alongside tier2a_model.py and joint_with_solar.py.
Does not edit existing model scripts or outputs.

The synthetic examples deliberately use known values rather than real site data.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from tier2a_model import ModelConfig, calculate_battery_costs, calculate_solar_costs
from joint_with_solar import solve_joint

OUTPUT = Path(__file__).resolve().parent / "output"
OUTPUT.mkdir(exist_ok=True)


def toy_data(n, wind, demand, price, solar_per_mwp=0.0):
    """Produce n consecutive days in one calendar year."""
    dates = pd.date_range("2025-01-01", periods=n, freq="D")
    def as_array(x):
        a = np.asarray(x, dtype=float)
        return np.full(n, float(a)) if a.ndim == 0 else a
    a, b, c, d = map(as_array, [wind, demand, price, solar_per_mwp])
    assert all(len(x) == n for x in [a, b, c, d])
    assert min(a.min(), b.min(), d.min()) >= 0
    return pd.DataFrame({
        "date": dates,
        "wind_available_mwh": a,
        "residual_demand_mwh": b,
        "avg_price_£_per_MWh": c,
        "solar_mwh_per_mwp": d,
    })


def close(actual, expected, name, atol=0.05):
    assert np.isclose(actual, expected, rtol=0, atol=atol), (
        f"FAILED {name}: expected {expected:.8f}, got {actual:.8f}"
    )
    print(f"PASS: {name} = {actual:,.4f}")


records = []

# TEST 1: No renewable surplus or demand shortfall; no new investment.
print("\n===== TEST 1: DEMAND IS SERVED BEFORE HYDROGEN =====")
cfg = ModelConfig()
cfg.solar_mwp = 0.0
df = toy_data(365, wind=240, demand=240, price=50)
res = solve_joint(df, cfg)
close(res["H"], 0.0, "Hydrogen size")
close(res["B"], 0.0, "Battery size")
close(res["incremental"], 0.0, "Annual incremental value")
assert np.isclose(np.minimum(df.wind_available_mwh, df.residual_demand_mwh).sum(), 87_600)
records.append({"test": "priority_no_surplus", "H_MW": res["H"], "B_MW": res["B"], "annual_net_GBP": res["incremental"], "result": "PASS"})

# TEST 2: Constant 120 MWh/day surplus, so electrolyser must be 120/24 = 5 MW.
print("\n===== TEST 2: EXACT HYDROGEN CAPACITY =====")
cfg = ModelConfig()
cfg.solar_mwp = 0.0
df = toy_data(365, wind=240, demand=120, price=50)
res = solve_joint(df, cfg)
expected_h2_mwh = 120.0 * 365
expected_tonnes = expected_h2_mwh / cfg.hydrogen_kwh_per_kg
r = cfg.discount_rate
crf = r * (1 + r) ** 25 / ((1 + r) ** 25 - 1)
h2_annual_cost_per_mw = 2_010_000 * (crf + 0.0275)
variable_cost_per_kg = 0.003114423 * 39.4
h2_value_per_mwh = (cfg.hydrogen_price_per_kg - variable_cost_per_kg) * 1000 / cfg.hydrogen_kwh_per_kg
expected_net = expected_h2_mwh * h2_value_per_mwh - 5 * h2_annual_cost_per_mw
close(res["H"], 5.0, "Hydrogen size")
close(res["B"], 0.0, "Battery size")
close(res["hydrogen_tonnes"], expected_tonnes, "Hydrogen tonnes")
close(res["incremental"], expected_net, "Annual incremental value")
records.append({"test": "constant_surplus_hydrogen", "H_MW": res["H"], "B_MW": res["B"], "annual_net_GBP": res["incremental"], "result": "PASS"})

# TEST 3: 20 MWp solar output is fully used to serve demand, not as surplus.
print("\n===== TEST 3: SOLAR DIRECT-TO-DEMAND BENEFIT =====")
cfg = ModelConfig()
cfg.solar_mwp = 20.0
df = toy_data(365, wind=120, demand=240, price=50, solar_per_mwp=1.0)
res = solve_joint(df, cfg)
expected_direct_solar_mwh = 20.0 * 365
expected_net = expected_direct_solar_mwh * 50 - 20 * calculate_solar_costs(cfg)
close(res["H"], 0.0, "Hydrogen size")
close(res["B"], 0.0, "Battery size")
close(res["incremental"], expected_net, "Direct solar value net of annual costs")
records.append({"test": "solar_direct_to_demand", "H_MW": res["H"], "B_MW": res["B"], "annual_net_GBP": res["incremental"], "result": "PASS"})

# TEST 4: Battery *should* be built on an alternating 2-day surplus/shortfall pattern.
# A 2-hour battery with 60% usable fraction can charge up to 1.2 MWh per MW daily.
# A full 90%-efficient cycle allows 1.08 MWh discharge per MW.
# Hence serving the entire 120-MWh high-price shortfall requires B = 120/1.08 MW.
print("\n===== TEST 4: BATTERY BUILDS UNDER EXTREME PRICE SPREAD =====")
cfg = ModelConfig()
cfg.solar_mwp = 0.0
cfg.hydrogen_price_per_kg = 0.0
n = 364
wind = np.tile([240.0, 0.0], n // 2)
demand = np.tile([0.0, 120.0], n // 2)
prices = np.tile([0.0, 1000.0], n // 2)
df = toy_data(n, wind, demand, prices)
res = solve_joint(df, cfg)
expected_B = 120.0 / (cfg.battery_duration_hours * cfg.battery_usable_fraction * cfg.battery_roundtrip_efficiency)
_, battery_cost_annual_per_mw = calculate_battery_costs(cfg)
expected_charge = 182 * (120 / cfg.battery_roundtrip_efficiency)
expected_discharge = 182 * 120.0
expected_net = 1000.0 * expected_discharge - expected_B * battery_cost_annual_per_mw
close(res["H"], 0.0, "Hydrogen size")
close(res["B"], expected_B, "Optimal battery size", atol=0.02)
close(res["battery_charge_mwh"], expected_charge, "Battery total charge", atol=0.1)
close(res["battery_discharge_mwh"], expected_discharge, "Battery total discharge", atol=0.1)
close(res["incremental"], expected_net, "Battery annual incremental value", atol=0.5)
records.append({"test": "battery_extreme_spread", "H_MW": res["H"], "B_MW": res["B"], "annual_net_GBP": res["incremental"], "result": "PASS"})

path = OUTPUT / "demand_first_toy_validation.csv"
pd.DataFrame(records).to_csv(path, index=False)
print("\n===== DEMAND-FIRST TOY VALIDATION RESULTS =====")
print(pd.DataFrame(records).round(3).to_string(index=False))
print(f"Saved: {path}")
print("ALL FOUR DEMAND-FIRST TOY TESTS: PASSED")
