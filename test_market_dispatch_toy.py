
import numpy as np
import pandas as pd

from tier2a_model import ModelConfig
from market_dispatch_model import solve_market


def make_data(dates, wind, prices):
    """Create a small synthetic dataset."""

    n = len(dates)

    return pd.DataFrame({
        "date": pd.to_datetime(dates),
        "wind_available_mwh": np.asarray(
            wind, dtype=float
        ),
        "residual_demand_mwh": np.zeros(n),
        "solar_mwh_per_mwp": np.zeros(n),
        "avg_price_£_per_MWh": np.asarray(
            prices, dtype=float
        ),
    })


def check(actual, expected, name, atol=0.05):
    assert np.isclose(
        actual, expected, atol=atol, rtol=0
    ), (
        f"{name}: expected {expected}, "
        f"got {actual}"
    )

    print(f"PASS: {name}")


# ==========================================
# TEST 1: NEGATIVE PRICES
# ==========================================

print("\n===== TOY TEST 1: NEGATIVE PRICES =====")

df = make_data(
    dates=[
        "2025-01-01",
        "2025-01-02",
        "2025-01-03",
    ],
    wind=[240, 240, 240],
    prices=[100, -10, 40],
)

cfg = ModelConfig()
cfg.solar_mwp = 0
cfg.hydrogen_price_per_kg = 0

result = solve_market(
    df, cfg, grid_export_mw=None
)

# Day 1: sell 240 MWh at £100
# Day 2: curtail 240 MWh at negative price
# Day 3: sell 240 MWh at £40
#
# No hydrogen or battery investment should
# be worthwhile over only three days.

check(result["H"], 0, "No electrolyser")
check(result["B"], 0, "No battery")

check(
    result["export_mwh"],
    480,
    "Positive-price electricity sold"
)

check(
    result["curtailed_mwh"],
    240,
    "Negative-price electricity curtailed"
)

check(
    result["market_baseline"],
    33600,
    "Correct market baseline"
)

check(
    result["annual_incremental_gbp"],
    0,
    "No-investment value"
)


# ==========================================
# TEST 2: GRID EXPORT CAP
# ==========================================

print("\n===== TOY TEST 2: GRID LIMIT =====")

# A 5 MW cap allows at most:
# 5 * 24 = 120 MWh/day.

result = solve_market(
    df, cfg, grid_export_mw=5.0
)

check(result["H"], 0, "No electrolyser")
check(result["B"], 0, "No battery")

check(
    result["export_mwh"],
    240,
    "Grid-limited exports"
)

check(
    result["curtailed_mwh"],
    480,
    "Grid-constrained curtailment"
)

check(
    result["market_baseline"],
    16800,
    "Grid-constrained baseline"
)

check(
    result["annual_incremental_gbp"],
    0,
    "No investment under grid cap"
)


# ==========================================
# TEST 3: HYDROGEN OPPORTUNITY COST
# ==========================================

print(
    "\n===== TOY TEST 3: HYDROGEN "
    "VERSUS ELECTRICITY SALES ====="
)

# Two repeated types of day:
#
# 182 days: electricity £10/MWh
# 183 days: electricity £300/MWh
#
# Each day produces 240 MWh of wind.
#
# Hydrogen value is between these two
# electricity prices at £9.50/kg.
#
# Expect hydrogen production on low-price
# days and electricity sales on high-price
# days.
#
# We use 365 days so annual capital costs
# are meaningful. The expected solution
# can still be calculated by hand.

dates = pd.date_range(
    "2025-01-01", periods=365, freq="D"
)

prices = np.concatenate([
    np.full(182, 10.0),
    np.full(183, 300.0),
])

df_year = make_data(
    dates=dates,
    wind=np.full(365, 240.0),
    prices=prices,
)

cfg2 = ModelConfig()
cfg2.solar_mwp = 0
cfg2.hydrogen_price_per_kg = 9.50
cfg2.hydrogen_offtake_tonnes = 5000.0

result = solve_market(
    df_year,
    cfg2,
    grid_export_mw=None
)

# Low-price days:
# 182 * 240 = 43,680 MWh for hydrogen
#
# High-price days:
# 183 * 240 = 43,920 MWh for sale
#
# Wind = 10 MW * 24 hours/day
# Therefore optimal H should be 10 MW.

check(
    result["H"],
    10,
    "Electrolyser capacity",
    atol=0.01
)

check(
    result["B"],
    0,
    "No battery"
)

check(
    result["hydrogen_tonnes_per_year"],
    43680 / cfg2.hydrogen_kwh_per_kg,
    "Hydrogen produced on cheap days"
)

check(
    result["export_mwh"],
    43920,
    "Electricity sold on expensive days"
)

check(
    result["curtailed_mwh"],
    0,
    "No unnecessary curtailment"
)

check(
    result["market_baseline"],
    182 * 240 * 10 + 183 * 240 * 300,
    "Known market baseline"
)

assert result["annual_incremental_gbp"] > 0
print("PASS: Hydrogen investment profitable")

print("\nALL MARKET DISPATCH TOY TESTS: PASSED")
