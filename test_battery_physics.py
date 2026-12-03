
import numpy as np
import xpress as xp

# Hand-checkable two-day battery test
power_mw = 20
duration_hours = 2
usable_fraction = 0.60
eta = np.sqrt(0.90)

usable_mwh = power_mw * duration_hours * usable_fraction

p = xp.problem(name="battery_physics_test")
p.controls.outputlog = 0

# Day 1: charge the battery
charge = p.addVariable(lb=0, ub=20, name="charge_day1")

# Day 2: discharge the battery
discharge = p.addVariable(lb=0, name="discharge_day2")

# Stored energy above the 20% minimum
soc1 = p.addVariable(lb=0, ub=usable_mwh)
soc2 = p.addVariable(lb=0, ub=usable_mwh)

p.addConstraint([
    soc1 == eta * charge,
    soc2 == soc1 - discharge / eta,
    soc2 == 0
])

p.setObjective(discharge, sense=xp.maximize)
p.optimize()

print("===== BATTERY PHYSICS TEST =====")
print("Charge MWh:", round(p.getSolution(charge), 4))
print("Discharge MWh:", round(p.getSolution(discharge), 4))
print("Final usable SOC:", round(p.getSolution(soc2), 4))

assert np.isclose(p.getSolution(discharge), 18.0, atol=1e-5)

print("BATTERY PHYSICS VALIDATION: PASSED")
