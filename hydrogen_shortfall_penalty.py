"""
Hydrogen contract-risk analysis: penalties for under-delivery.

Part 1 (fixed contract): the 5,000 t/year commitment is kept and a penalty is
charged for every kg not delivered, at GBP 0, 2, 5 and 9.50 per kg.
Part 2 (optimised contract): the promised volume is chosen by the model,
between 0 and 10,000 t/year, for penalties from GBP 1 to 9.50 per kg.

Outputs:
    output/hydrogen_shortfall_penalty.csv
    output/hydrogen_optimal_contract.csv
    output/report_figures/12_hydrogen_contract_penalties.png / .svg

Run: python3 hydrogen_shortfall_penalty.py   (add --fixed-only to skip part 2)
"""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from tier2a_model import ModelConfig, load_data
from hydrogen_contract_model import solve_contract


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "output"
FIGURES = OUTPUT / "report_figures"

# Validated Tier 1 baseline (joint_with_solar.py, lecturer prices, demand first)
BASELINE_MW = 87.793
BASELINE_VALUE = 15_104_796.67

# Penalty levels in GBP per kg of hydrogen not delivered
FIXED_PENALTIES = (0.0, 2.0, 5.0, 9.5)
OPTIMISED_PENALTIES = (1.0, 2.0, 5.0, 6.0, 7.0, 8.0, 9.0, 9.5)
MAX_CONTRACT_TONNES = 10_000.0


def evaluate(df, penalty, optimise_volume):
    """Solve one scenario (Tier 1: no new solar) and return a results row."""
    config = ModelConfig()
    config.tier = "1"
    config.solar_mwp = 0
    result = solve_contract(df, config, penalty_per_kg=penalty, optimise_volume=optimise_volume,
                            max_contract_tonnes=MAX_CONTRACT_TONNES)
    record = {
        "contract_type": "optimised" if optimise_volume else "fixed_5000",
        "penalty_gbp_per_kg": penalty,
        "contract_tonnes_per_year": result["contract_tonnes"],
        "contract_at_upper_bound": result["contract_tonnes"] >= MAX_CONTRACT_TONNES - 1e-3,
        "electrolyser_mw": result["H"],
        "battery_mw": result["B"],
        "average_delivered_tonnes_per_year": result["hydrogen_tonnes"],
        "average_shortfall_tonnes_per_year": result["average_shortfall_tonnes"],
        "worst_year_shortfall_tonnes": result["worst_year_shortfall_tonnes"],
        "annual_penalty_gbp": result["annual_penalty_gbp"],
        "annual_incremental_value_gbp": result["incremental"],
        "electrolyser_capex_gbp": 2_010_000 * result["H"],
    }
    # Delivery and shortfall for each historical year
    for year, delivered in sorted(result["delivery_tonnes_by_year"].items()):
        record[f"delivered_tonnes_{year}"] = delivered
        record[f"shortfall_tonnes_{year}"] = result["shortfall_tonnes_by_year"][year]
    return record


def draw(fixed, optimised):
    """Figure 12: value under a fixed contract, and the optimised contract size."""
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)

    # Left: annual value of the fixed 5,000 t contract as the penalty rises
    axes[0].plot(fixed["penalty_gbp_per_kg"], fixed["annual_incremental_value_gbp"] / 1e6, "o-", linewidth=2)
    axes[0].axhline(0, color="gray", linestyle="--", linewidth=1)
    axes[0].set(xlabel="Penalty (£/kg)", ylabel="Annual incremental contribution (£m)",
                title="Fixed 5,000-tonne commitment")
    axes[0].grid(alpha=0.3)

    # Right: volume promised versus volume actually delivered
    axes[1].plot(optimised["penalty_gbp_per_kg"], optimised["contract_tonnes_per_year"], "o-",
                 linewidth=2, label="Contracted")
    axes[1].plot(optimised["penalty_gbp_per_kg"], optimised["average_delivered_tonnes_per_year"], "s-",
                 linewidth=2, label="Delivered (average)")
    axes[1].axhline(MAX_CONTRACT_TONNES, color="gray", linestyle=":", linewidth=1)
    axes[1].text(optimised["penalty_gbp_per_kg"].min(), MAX_CONTRACT_TONNES * 1.01,
                 "upper bound tested (10,000 t)", fontsize=9, color="gray")
    axes[1].set(xlabel="Penalty (£/kg)", ylabel="Hydrogen (tonnes/year)", title="Optimised annual contract")
    axes[1].legend()
    axes[1].grid(alpha=0.3)

    for ext in ("png", "svg"):
        fig.savefig(FIGURES / f"12_hydrogen_contract_penalties.{ext}", dpi=220, bbox_inches="tight")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixed-only", action="store_true")
    args = parser.parse_args()
    OUTPUT.mkdir(exist_ok=True)
    df = load_data()

    # ==========================================
    # PART 1: FIXED 5,000 T CONTRACT
    # ==========================================
    fixed_rows = []
    for penalty in FIXED_PENALTIES:
        row = evaluate(df, penalty, False)
        fixed_rows.append(row)
        pd.DataFrame(fixed_rows).to_csv(OUTPUT / "hydrogen_shortfall_penalty.csv", index=False)
        print(f"Fixed penalty £{penalty:g}/kg: H={row['electrolyser_mw']:.3f} MW; "
              f"value=£{row['annual_incremental_value_gbp']:,.2f}/yr", flush=True)

    # Validation 1: the zero-penalty run must reproduce the validated baseline
    fixed = pd.DataFrame(fixed_rows)
    base = fixed.iloc[0]
    if abs(base["electrolyser_mw"] - BASELINE_MW) > 0.02:
        raise AssertionError("Zero-penalty electrolyser capacity differs from the validated baseline")
    if abs(base["annual_incremental_value_gbp"] - BASELINE_VALUE) > 2:
        raise AssertionError("Zero-penalty objective differs from the validated baseline")
    if abs(base["battery_mw"]) > 0.001:
        raise AssertionError("Unexpected battery in zero-penalty baseline")

    for i, row in fixed.iterrows():
        # Validation 2: penalty paid = GBP/kg * 1,000 * average shortfall
        expected_penalty = 1000 * row["penalty_gbp_per_kg"] * row["average_shortfall_tonnes_per_year"]
        if abs(row["annual_penalty_gbp"] - expected_penalty) > 1:
            raise AssertionError("Penalty arithmetic mismatch")
        # Validation 3: keeping the baseline plant is always allowed, so the value
        # can never fall below baseline value minus penalty on the baseline shortfall
        lower_bound = (base["annual_incremental_value_gbp"]
                       - 1000 * row["penalty_gbp_per_kg"] * base["average_shortfall_tonnes_per_year"])
        if row["annual_incremental_value_gbp"] < lower_bound - 1:
            raise AssertionError("Fixed-capacity economic lower bound violated")
        # Validation 4: a higher penalty can never increase the value
        if i and row["annual_incremental_value_gbp"] > fixed.iloc[i-1]["annual_incremental_value_gbp"] + 1:
            raise AssertionError("Contract value unexpectedly increases with penalty")

    # ==========================================
    # PART 2: OPTIMISED CONTRACT VOLUME
    # ==========================================
    optimised_rows = []
    if not args.fixed_only:
        for penalty in OPTIMISED_PENALTIES:
            row = evaluate(df, penalty, True)
            optimised_rows.append(row)
            pd.DataFrame(optimised_rows).to_csv(OUTPUT / "hydrogen_optimal_contract.csv", index=False)
            print(f"Optimised penalty £{penalty:g}/kg: V={row['contract_tonnes_per_year']:.1f} t; "
                  f"H={row['electrolyser_mw']:.3f} MW; value=£{row['annual_incremental_value_gbp']:,.2f}/yr",
                  flush=True)
        draw(fixed, pd.DataFrame(optimised_rows))
    print("HYDROGEN SHORTFALL ANALYSIS COMPLETE", flush=True)


if __name__ == "__main__":
    main()
