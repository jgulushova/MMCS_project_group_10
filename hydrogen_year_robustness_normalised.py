
"""
Compare historical and mean-normalised hydrogen price robustness.

Keeps hydrogen_year_robustness.csv untouched. run next to tier2a_model.py
and joint_market_linked_hydrogen.py in Xpress_Tier2A.
"""

from pathlib import Path
import numpy as np
import pandas as pd

from tier2a_model import ModelConfig, load_data
from joint_market_linked_hydrogen import solve_joint


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)

TARGET_PRICE = 9.50

# ==========================================
# 1. LOAD EXISTING DATA AND HYDROGEN PRICES
# ==========================================

full = load_data()

linked = pd.read_csv(
    OUT / "market_linked_hydrogen_prices.csv",
    parse_dates=["date"]
)

full = full.merge(
    linked[["date", "hydrogen_price_market_linked"]],
    on="date",
    how="left",
    validate="one_to_one"
)

assert len(full) == 2192
assert full["hydrogen_price_market_linked"].notna().all()


# ==========================================
# 2. DEFINE HISTORICAL YEAR SCENARIOS
# ==========================================

all_years = list(range(2020, 2026))

year_scenarios = {
    "all_years": all_years,
    "without_2022": [
        y for y in all_years if y != 2022
    ],
    "without_2020": [
        y for y in all_years if y != 2020
    ],
}

price_scenarios = [
    "fixed_9_50",
    "market_linked_original",
    "market_linked_renormalised",
]


# ==========================================
# 3. RUN ALL NINE XPRESS OPTIMISATIONS
# ==========================================

rows = []

for price_case in price_scenarios:

    for sample, chosen_years in year_scenarios.items():

        df = full.loc[
            full["date"].dt.year.isin(chosen_years)
        ].copy().reset_index(drop=True)

        raw = df[
            "hydrogen_price_market_linked"
        ].to_numpy(dtype=float)

        raw_mean = float(raw.mean())

        if price_case == "fixed_9_50":

            prices = np.full(
                len(df),
                TARGET_PRICE
            )

            factor = 1.0

        elif price_case == "market_linked_original":

            prices = raw
            factor = 1.0

        else:

            # Rescale the selected sample's
            # day-weighted price mean to £9.50/kg.
            #
            # This is an alternative sensitivity,
            # not a correction to the original
            # historical stress test.

            assert raw_mean > 0

            factor = TARGET_PRICE / raw_mean

            prices = raw * factor

            assert np.isclose(
                prices.mean(),
                TARGET_PRICE,
                atol=1e-9
            )

        df["hydrogen_price_gbp_per_kg"] = prices

        cfg = ModelConfig()

        cfg.solar_mwp = 0.0
        cfg.hydrogen_price_per_kg = TARGET_PRICE
        cfg.hydrogen_offtake_tonnes = 5000.0

        print(
            f"\n{price_case} | {sample} | "
            f"days={len(df)} | "
            f"mean_price=£{prices.mean():.4f}/kg | "
            f"factor={factor:.5f}",
            flush=True
        )

        sol = solve_joint(df, cfg)

        if (
            sol["B"] > 1e-5
            and sample == "without_2022"
        ):
            raise RuntimeError(
                "Positive battery with non-consecutive "
                "years: SOC needs year resets."
            )

        rows.append({
            "hydrogen_price_scenario": price_case,
            "year_scenario": sample,
            "years_included": len(chosen_years),
            "days_included": len(df),
            "original_sample_price_mean_gbp_per_kg":
                raw_mean,
            "effective_hydrogen_price_mean_gbp_per_kg":
                float(prices.mean()),
            "price_rescaling_factor": factor,
            "electrolyser_mw": float(sol["H"]),
            "battery_mw": float(sol["B"]),
            "hydrogen_tonnes_per_year":
                float(sol["hydrogen_tonnes"]),
            "annual_incremental_gbp":
                float(sol["incremental"]),
        })


# ==========================================
# 4. COLLECT RESULTS
# ==========================================

results = pd.DataFrame(rows)


def cell(p, y):

    a = results.loc[
        (results["hydrogen_price_scenario"] == p)
        & (results["year_scenario"] == y)
    ]

    assert len(a) == 1

    return a.iloc[0]


# ==========================================
# 5. REPRODUCE THE SIX ORIGINAL RESULTS
# ==========================================

checks = [
    (
        "fixed_9_50",
        "all_years",
        15104796.672290206
    ),
    (
        "fixed_9_50",
        "without_2022",
        12365539.503318042
    ),
    (
        "fixed_9_50",
        "without_2020",
        13711816.1577777
    ),
    (
        "market_linked_original",
        "all_years",
        18309749.37672994
    ),
    (
        "market_linked_original",
        "without_2022",
        3959112.053514216
    ),
    (
        "market_linked_original",
        "without_2020",
        23128365.901974835
    ),
]

for p, y, expected in checks:

    assert np.isclose(
        cell(p, y)["annual_incremental_gbp"],
        expected,
        atol=1.0,
        rtol=0
    ), (p, y)


# No change to the full sample when its
# mean already equals £9.50/kg.

assert np.isclose(
    cell(
        "market_linked_renormalised",
        "all_years"
    )["annual_incremental_gbp"],

    cell(
        "market_linked_original",
        "all_years"
    )["annual_incremental_gbp"],

    atol=1.0
)


# ==========================================
# 6. SAVE THE NEW RESULTS
# ==========================================

outpath = (
    OUT / "hydrogen_year_robustness_normalised.csv"
)

results.to_csv(
    outpath,
    index=False
)

show = results[
    [
        "hydrogen_price_scenario",
        "year_scenario",
        "effective_hydrogen_price_mean_gbp_per_kg",
        "electrolyser_mw",
        "hydrogen_tonnes_per_year",
        "annual_incremental_gbp",
    ]
].copy()

show["annual_incremental_gbp"] /= 1e6

show = show.rename(
    columns={
        "annual_incremental_gbp":
            "annual_net_gbp_million"
    }
)


# ==========================================
# 7. PRINT RESULTS
# ==========================================

print(
    "\n===== ORIGINAL VS RE-NORMALISED ROBUSTNESS ====="
)

print(
    show.round(3).to_string(index=False)
)

print(f"\nSaved: {outpath.name}")

print("ORIGINAL SIX RESULTS REPRODUCED: PASSED")

print(
    "HYDROGEN NORMALISATION COMPARISON: COMPLETED"
)
