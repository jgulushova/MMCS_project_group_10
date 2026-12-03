"""Seven-factor one-at-a-time sensitivity for the validated demand-first model.

Place alongside tier2a_model.py and joint_with_solar_tornado.py, in Xpress_Tier2A.
Run: python solar_investment_tornado.py

REFERENCE: 98 MWp solar + optimised hydrogen/battery, Ofgem-monthly-scaled
prices, 2020-2025. For each assumption, reoptimise BOTH 0 and 98 MWp.

Reports two DISTINCT metrics:
  1. Portfolio incremental value: net annual economic value relative to
     the no-new-investment demand-first baseline (not a profit or cashflow).
  2. Solar's incremental value: portfolio value with 98 MWp MINUS the value
     from separately optimised hydrogen/battery with 0 MWp. The same changed
     input is used on both sides. It is not the accounting return on solar.

The original LP code remains unchanged. In this driver, the electrolyser
CAPEX assumption is parameterised via a separate validated-code clone.
"""

from pathlib import Path
from copy import deepcopy
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from tier2a_model import ModelConfig, load_data
from joint_with_solar_tornado import solve_joint

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(parents=True, exist_ok=True)
PRICE_COL = "avg_price_£_per_MWh"
REFERENCE_SOLAR_MWP = 98.0
REFERENCE_PR = 0.80  # Already embedded in original ERA5 solar profile.
REFERENCE_H2_CAPEX = 2_010_000.0


def load_price_scenarios():
    lecturer = load_data()
    comparison = pd.read_csv(
        OUT / "electricity_monthly_comparison.csv", parse_dates=["month"]
    )
    comparison["period"] = comparison["month"].dt.to_period("M")
    assert len(comparison) == 72
    assert not comparison["period"].duplicated().any()
    assert (comparison["lecturer_price"] > 0).all()
    factors = (comparison.set_index("period")["ofgem_price"] /
               comparison.set_index("period")["lecturer_price"])
    day_factors = lecturer["date"].dt.to_period("M").map(factors)
    assert day_factors.notna().all()
    ofgem = lecturer.copy()
    ofgem[PRICE_COL] = lecturer[PRICE_COL].to_numpy(float) * day_factors.to_numpy(float)
    actual = ofgem.groupby(ofgem["date"].dt.to_period("M"))[PRICE_COL].mean()
    target = comparison.set_index("period")["ofgem_price"].reindex(actual.index)
    assert np.allclose(actual.to_numpy(), target.to_numpy(), atol=1e-5, rtol=0)
    assert np.isclose(lecturer[PRICE_COL].mean(), 47.55, atol=.05)
    assert np.isclose(ofgem[PRICE_COL].mean(), 105.60, atol=.05)
    print("72-MONTH OFGEM PRICE CHECK: PASSED", flush=True)
    return {"lecturer": lecturer, "ofgem": ofgem}


# Explicitly predefine both endpoints. These are ASSUMPTIONS, not
# probability-weighted future scenarios. The lecturer/Ofgem factor is
# deliberately one-sided: the base case is already the Ofgem endpoint.
FACTORS = [
    ("Hydrogen sale price", "h2_price", 5.0, 12.0, "£5/kg", "£12/kg"),
    ("Hydrogen offtake cap", "offtake", 2500.0, 10000.0,
     "2,500 t/year", "10,000 t/year"),
    ("Electricity-price benchmark", "electricity", "lecturer", "ofgem",
     "Lecturer", "Ofgem"),
    ("Electrolyser CAPEX", "h2_capex", REFERENCE_H2_CAPEX*.75,
     REFERENCE_H2_CAPEX*1.25, "−25%", "+25%"),
    ("Solar CAPEX", "solar_capex", 659000*.75, 659000*1.25,
     "−25%", "+25%"),
    ("Real discount rate", "discount", .035, .07, "3.5%", "7%"),
    ("Solar performance ratio", "pr", .70, .90, "0.70", "0.90"),
]


def optimise_one(df, cfg, label):
    print(f"    Solving {label} | solar={cfg.solar_mwp:g} MWp", flush=True)
    solution = solve_joint(df, cfg)
    # The battery has always been zero in validated cases. If sensitivity
    # selects B > 0, keep result but explicitly show it in outputs.
    return {
        "annual_incremental_gbp": float(solution["incremental"]),
        "electrolyser_mw": float(solution["H"]),
        "battery_mw": float(solution["B"]),
        "hydrogen_tonnes_per_year": float(solution["hydrogen_tonnes"]),
    }


def evaluate(name, settings, price_sets):
    df = price_sets[settings["electricity"]].copy()
    df["solar_mwh_per_mwp"] *= settings["pr"] / REFERENCE_PR
    # IMPORTANT: solar profile in original CSV already contains PR = 0.8.
    # We scale its existing yield; do not apply PR a second time.
    rows = []
    for solar in (0.0, REFERENCE_SOLAR_MWP):
        cfg = ModelConfig()
        cfg.solar_mwp = solar
        cfg.hydrogen_price_per_kg = float(settings["h2_price"])
        cfg.hydrogen_offtake_tonnes = float(settings["offtake"])
        cfg.solar_capex_gbp_per_mwp = float(settings["solar_capex"])
        cfg.discount_rate = float(settings["discount"])
        cfg.electrolyser_capex_gbp_per_mw = float(settings["h2_capex"])
        sol = optimise_one(df, cfg, name)
        rows.append({
            "case": name,
            "price_benchmark": settings["electricity"],
            "hydrogen_price_gbp_per_kg": cfg.hydrogen_price_per_kg,
            "hydrogen_offtake_tonnes_per_year": cfg.hydrogen_offtake_tonnes,
            "electrolyser_capex_gbp_per_mw": cfg.electrolyser_capex_gbp_per_mw,
            "solar_capex_gbp_per_mwp": cfg.solar_capex_gbp_per_mwp,
            "discount_rate": cfg.discount_rate,
            "solar_performance_ratio": settings["pr"],
            "solar_mwp": solar,
            **sol,
        })
    return rows


def save_tornado(ranges, key, filename, xlabel):
    # This is a two-ended range plot (not a percent-change bar chart).
    # One-sided lecturer/Ofgem price comparison is labelled explicitly.
    ordered = ranges.copy()
    ordered["range_width"] = (ordered[f"high_{key}"] -
                              ordered[f"low_{key}"]).abs()
    ordered = ordered.sort_values("range_width", ascending=True)
    fig, ax = plt.subplots(figsize=(11.5, 5.8))
    y = np.arange(len(ordered))
    for pos, (_, r) in enumerate(ordered.iterrows()):
        lo, hi = r[f"low_{key}"], r[f"high_{key}"]
        ax.plot([lo, hi], [pos, pos], linewidth=6, solid_capstyle="round")
        ax.scatter([lo], [pos], s=40, label="Low assumption" if pos == 0 else None,
                   marker="o", zorder=4)
        ax.scatter([hi], [pos], s=40, label="High assumption" if pos == 0 else None,
                   marker="s", zorder=4)
    baseline = float(ranges[f"base_{key}"].iloc[0])
    ax.axvline(baseline, linestyle="--", linewidth=1.5,
               label=f"Reference: £{baseline:.3f}m/year")
    ax.set_yticks(y, ordered["factor"])
    ax.set_xlabel(xlabel)
    ax.set_title("98 MWp solar, demand-first: one-at-a-time sensitivity")
    ax.grid(axis="x", alpha=0.25)
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / (filename + ".png"), dpi=220, bbox_inches="tight")
    fig.savefig(OUT / (filename + ".svg"), bbox_inches="tight")
    plt.close(fig)


def main():
    prices = load_price_scenarios()
    reference = {
        "h2_price": 9.5,
        "offtake": 5000.0,
        "electricity": "ofgem",
        "h2_capex": REFERENCE_H2_CAPEX,
        "solar_capex": 659000.0,
        "discount": .05,
        "pr": .80,
    }
    rows = evaluate("reference", reference, prices)
    # Anchor check against the full joint Xpress model in the saved ZIP.
    zero, solar98 = rows
    assert np.isclose(zero["annual_incremental_gbp"],
                      15104796.672290437, atol=1.0, rtol=0), zero
    assert np.isclose(solar98["annual_incremental_gbp"],
                      16266349.38440971, atol=1.0, rtol=0), solar98
    assert abs(zero["battery_mw"]) < 1e-5
    assert abs(solar98["battery_mw"]) < 1e-5
    print("SENSITIVITY ENGINE BASE-CASE ANCHORS: PASSED", flush=True)

    for factor, parameter, low, high, low_label, high_label in FACTORS:
        print(f"\n=== {factor}: {low_label} versus {high_label} ===", flush=True)
        for bound, value in (("low", low), ("high", high)):
            settings = deepcopy(reference)
            settings[parameter] = value
            name = parameter + "_" + bound
            # Reuse Ofgem reference instead of rerunning the same LP twice.
            if settings == reference:
                temp = [{**r, "case": name} for r in rows[:2]]
            else:
                temp = evaluate(name, settings, prices)
            for r in temp:
                r.update(factor=factor, bound=bound,
                         bound_setting=low_label if bound == "low" else high_label)
            # When copied, don't mutate the base-case rows.
            rows.extend(temp)

    full = pd.DataFrame(rows)
    if len(full) != 30:
        raise AssertionError(f"Expected 30 scenario rows; got {len(full)}")
    full["portfolio_annual_net_gbp_m"] = full["annual_incremental_gbp"] / 1e6
    gains = full.pivot(index="case", columns="solar_mwp",
                       values="annual_incremental_gbp")
    gains["solar_net_gain_gbp"] = gains[REFERENCE_SOLAR_MWP] - gains[0.0]
    full["solar_gain_gbp_m"] = (full["case"].map(gains["solar_net_gain_gbp"])
                               / 1e6)
    full.to_csv(OUT / "solar_tornado_all_runs.csv", index=False)

    # A single row per factor, including the reference and both endpoints.
    base_portfolio = float(solar98["annual_incremental_gbp"] / 1e6)
    base_solar_gain = float((solar98["annual_incremental_gbp"] -
                             zero["annual_incremental_gbp"]) / 1e6)
    range_rows = []
    for factor, parameter, low, high, low_label, high_label in FACTORS:
        low_case, high_case = parameter + "_low", parameter + "_high"
        low_row = full.loc[(full["case"] == low_case) &
                           (full["solar_mwp"] == REFERENCE_SOLAR_MWP)].iloc[0]
        high_row = full.loc[(full["case"] == high_case) &
                            (full["solar_mwp"] == REFERENCE_SOLAR_MWP)].iloc[0]
        range_rows.append({
            "factor": factor, "low_assumption": low_label,
            "high_assumption": high_label,
            "base_portfolio_m": base_portfolio,
            "low_portfolio_m": low_row["portfolio_annual_net_gbp_m"],
            "high_portfolio_m": high_row["portfolio_annual_net_gbp_m"],
            "base_solar_gain_m": base_solar_gain,
            "low_solar_gain_m": low_row["solar_gain_gbp_m"],
            "high_solar_gain_m": high_row["solar_gain_gbp_m"],
            "low_hydrogen_mw": low_row["electrolyser_mw"],
            "high_hydrogen_mw": high_row["electrolyser_mw"],
            "low_battery_mw": low_row["battery_mw"],
            "high_battery_mw": high_row["battery_mw"],
        })
    ranges = pd.DataFrame(range_rows)
    ranges.to_csv(OUT / "solar_tornado_ranges.csv", index=False)

    print("\n===== ONE-AT-A-TIME TORNADO SENSITIVITY (£m/year) =====")
    print(ranges[["factor", "low_assumption", "high_assumption",
                  "low_portfolio_m", "high_portfolio_m",
                  "low_solar_gain_m", "high_solar_gain_m"]].round(3)
          .to_string(index=False))
    print("\nReference: 98 MWp; Ofgem monthly scaled; £9.50/kg hydrogen")
    print(f"Reference portfolio annual net: £{base_portfolio:.3f}m")
    print(f"Reference incremental solar gain: £{base_solar_gain:.3f}m")

    save_tornado(ranges, "portfolio_m", "tornado_portfolio_98MWp",
                 "Annual incremental portfolio value (£m/year)")
    save_tornado(ranges, "solar_gain_m", "tornado_solar_gain_98MWp",
                 "Annual net benefit of 98 MWp vs zero solar (£m/year)")
    print("\nSENSITIVITY ENGINE BASE-CASE ANCHORS: PASSED")
    print("TORNADO SENSITIVITY: COMPLETED")
    print("Saved: solar_tornado_all_runs.csv; solar_tornado_ranges.csv")
    print("Saved: tornado_portfolio_98MWp.png/.svg; tornado_solar_gain_98MWp.png/.svg")


if __name__ == "__main__":
    main()