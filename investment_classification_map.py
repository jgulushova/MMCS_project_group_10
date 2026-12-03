"""

MMCS Tier 2A -- M1: the investment classification map suggested in the meeting by Kit.

No new optimiser formulation is introduced: this is a sensitivity map using
our existing validated demand-first daily LP, 2020-2025, zero new solar.
Battery break-even and classifications are conditional on daily resolution.

"""

from __future__ import annotations

import argparse
import csv
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

from tier2a_model import ModelConfig, load_data
from joint_with_solar import solve_joint

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "output"
FIGURES = OUTPUT / "report_figures"
RESULTS = OUTPUT / "investment_classification_map.csv"

H2_PRICES = (3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.5, 11.0, 12.0)
BATTERY_COSTS_EUR_PER_MWH = (
    5_000, 10_000, 15_000, 20_000, 25_000, 35_000,
    50_000, 75_000, 100_000, 150_000, 200_000, 288_000,
)

# These four first runs test our reference and the battery-cost transition.
PILOT_CASES = (
    (9.5, 288_000),  # validated base case: hydrogen only
    (9.5, 20_000),   # below known battery first-build threshold
    (9.5, 25_000),   # above known battery first-build threshold
    (3.0, 288_000),  # hydrogen is not viable at reference battery CAPEX
)

CAPACITY_TOL_MW = 0.1

FIELDNAMES = (
    "hydrogen_price_gbp_per_kg",
    "battery_cost_eur_per_mwh",
    "electrolyser_mw",
    "battery_mw",
    "annual_incremental_gbp",
    "hydrogen_tonnes_per_year",
    "investment_class",
    "solve_seconds",
)

CLASS_TO_ID = {
    "Neither technology": 0,
    "Electrolyser only": 1,
    "Battery only": 2,
    "Both technologies": 3,
}


def classify(h_mw: float, b_mw: float) -> str:
    h = h_mw >= CAPACITY_TOL_MW
    b = b_mw >= CAPACITY_TOL_MW
    if h and b:
        return "Both technologies"
    if h:
        return "Electrolyser only"
    if b:
        return "Battery only"
    return "Neither technology"


def key(h2_price: float, battery_cost: float):
    return (round(float(h2_price), 3), round(float(battery_cost)))


def existing_results():
    """Read completed rows so interrupted runs can be resumed."""
    found = {}
    if not RESULTS.is_file():
        return found

    with RESULTS.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != FIELDNAMES:
            raise ValueError(
                "Existing M1 CSV has different columns. Keep it as a backup "
                "and remove/rename that CSV before a fresh run."
            )
        for row in reader:
            k = key(row["hydrogen_price_gbp_per_kg"],
                    row["battery_cost_eur_per_mwh"])
            if k in found:
                raise ValueError(f"Duplicated classification-map scenario: {k}")
            if k not in ALL_CASES:
                raise ValueError(f"Unexpected prior scenario in CSV: {k}")
            if row["investment_class"] != classify(
                float(row["electrolyser_mw"]), float(row["battery_mw"])
            ):
                raise ValueError(f"Invalid stored investment class: {k}")
            found[k] = row
    return found


def append_result(row: dict):
    """Commit one row immediately after each successful Xpress solve."""
    is_new = not RESULTS.is_file()
    with RESULTS.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def solve_case(df: pd.DataFrame, h2_price: float, battery_cost: int):
    cfg = ModelConfig()
    cfg.tier = "1"                   # zero solar by construction
    cfg.solar_mwp = 0.0
    cfg.hydrogen_price_per_kg = float(h2_price)
    cfg.hydrogen_offtake_tonnes = 5_000.0
    cfg.battery_capex_eur_per_mwh = float(battery_cost)

    start = time.perf_counter()
    sol = solve_joint(df, cfg)
    elapsed = time.perf_counter() - start
    H, B = float(sol["H"]), float(sol["B"])
    net = float(sol["incremental"])

    if not np.isfinite([H, B, net]).all() or H < -1e-5 or B < -1e-5:
        raise AssertionError("Invalid or non-finite optimisation result")

    return {
        "hydrogen_price_gbp_per_kg": h2_price,
        "battery_cost_eur_per_mwh": battery_cost,
        "electrolyser_mw": f"{max(0.0, H):.8f}",
        "battery_mw": f"{max(0.0, B):.8f}",
        "annual_incremental_gbp": f"{net:.6f}",
        "hydrogen_tonnes_per_year": f"{float(sol['hydrogen_tonnes']):.6f}",
        "investment_class": classify(H, B),
        "solve_seconds": f"{elapsed:.3f}",
    }


def validate_anchors(rows: dict):
    """Ground the map in already validated economic break-even results."""
    k = key(9.5, 288_000)
    if k in rows:
        ref = rows[k]
        h = float(ref["electrolyser_mw"])
        b = float(ref["battery_mw"])
        val = float(ref["annual_incremental_gbp"])
        assert abs(h - 87.793228678) < 0.05, ("Base electrolyser MW", h)
        assert b < CAPACITY_TOL_MW, ("Base battery MW", b)
        assert abs(val - 15_104_796.6723) < 10.0, ("Base net value", val)
        print("BASE CASE REPRODUCED: PASSED", flush=True)

    low = rows.get(key(9.5, 20_000))
    high = rows.get(key(9.5, 25_000))
    if low is not None and high is not None:
        assert float(low["battery_mw"]) >= CAPACITY_TOL_MW, (
            "Battery should build below the ~€22k/MWh breakpoint", low)
        assert float(high["battery_mw"]) < CAPACITY_TOL_MW, (
            "Battery should not build above the ~€22k/MWh breakpoint", high)
        print("BATTERY THRESHOLD CROSSING: PASSED (between €20k and €25k)",
              flush=True)

    low_h = rows.get(key(3.0, 288_000))
    if low_h is not None:
        assert float(low_h["electrolyser_mw"]) < CAPACITY_TOL_MW
        assert float(low_h["battery_mw"]) < CAPACITY_TOL_MW
        print("LOW HYDROGEN PRICE CONTROL: PASSED", flush=True)


def cell_edges(centres, log_scale=False):
    v = np.asarray(centres, dtype=float)
    if log_scale:
        mids = np.sqrt(v[:-1] * v[1:])
        return np.r_[v[0] ** 2 / mids[0], mids, v[-1] ** 2 / mids[-1]]
    mids = (v[:-1] + v[1:]) / 2
    return np.r_[v[0] - (mids[0] - v[0]), mids,
                 v[-1] + (v[-1] - mids[-1])]


def generate_figure(rows):
    """Plot exactly the completed 9x12 discrete classification grid."""
    if len(rows) != len(ALL_CASES):
        print(f"Figure not yet generated: {len(rows)}/108 cases complete.",
              flush=True)
        return

    values = np.empty((len(BATTERY_COSTS_EUR_PER_MWH), len(H2_PRICES)))
    for j, cost in enumerate(BATTERY_COSTS_EUR_PER_MWH):
        for i, price in enumerate(H2_PRICES):
            values[j, i] = CLASS_TO_ID[rows[key(price, cost)]["investment_class"]]

    # Categorical colours; no interpolation between discrete optimisations.
    cmap = ListedColormap(["#e7e7e7", "#2274b5", "#f3a03c", "#8054a5"])
    norm = BoundaryNorm(np.arange(-0.5, 4.5, 1), 4)
    fig, ax = plt.subplots(figsize=(11.0, 7.2))
    ax.pcolormesh(
        cell_edges(H2_PRICES),
        cell_edges(BATTERY_COSTS_EUR_PER_MWH, log_scale=True),
        values, cmap=cmap, norm=norm, shading="flat",
        edgecolors="white", linewidth=0.6,
    )
    ax.set_yscale("log")
    ax.set_xticks(H2_PRICES)
    ax.set_xticklabels([f"£{v:g}" for v in H2_PRICES])
    ax.set_yticks(BATTERY_COSTS_EUR_PER_MWH)
    ax.set_yticklabels([f"€{int(c/1000):,}k" for c in BATTERY_COSTS_EUR_PER_MWH])
    ax.minorticks_off()
    ax.set_xlabel("Hydrogen sale price (£/kg)")
    ax.set_ylabel("Battery CAPEX (€ per MWh installed; log scale)")
    ax.set_title("Optimal investment regime | six-year demand-first model")
    ax.plot(9.5, 288_000, marker="*", markersize=18,
            markerfacecolor="white", markeredgecolor="black",
            markeredgewidth=1.4, zorder=5)
    ax.annotate("Base case\nH 87.79 MW; B 0 MW",
                (9.5, 288_000), xytext=(-18, -12),
                textcoords="offset points", ha="right", va="top",
                fontsize=9, color="black")

    handles = [Patch(facecolor=cmap(i), label=name)
               for name, i in CLASS_TO_ID.items()]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.19),
              ncol=4, frameon=False, fontsize=9)
    fig.subplots_adjust(bottom=0.23, left=0.16, right=0.98, top=0.91)
    FIGURES.mkdir(parents=True, exist_ok=True)
    for extension in ("png", "svg"):
        path = FIGURES / f"09_investment_classification_map.{extension}"
        fig.savefig(path, dpi=240, bbox_inches="tight")
        print(f"Saved: {path}", flush=True)
    plt.close(fig)

    cats = pd.Series([r["investment_class"] for r in rows.values()]).value_counts()
    print("\n===== NUMBER OF GRID CELLS PER INVESTMENT CLASS =====")
    for name in CLASS_TO_ID:
        print(f"  {name:<22} {int(cats.get(name, 0))}")
    print("INVESTMENT CLASSIFICATION MAP: COMPLETED", flush=True)


ALL_CASES = {key(p, c) for p in H2_PRICES for c in BATTERY_COSTS_EUR_PER_MWH}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true",
                        help="Solve the four anchor cases only, then stop")
    args = parser.parse_args()

    OUTPUT.mkdir(parents=True, exist_ok=True)
    rows = existing_results()
    print("\n===== M1 INVESTMENT CLASSIFICATION MAP =====")
    print("Six-year demand-first | 0 MWp solar | lecturer electricity prices")
    print(f"Already saved: {len(rows)} / 108 scenarios", flush=True)

    if args.pilot:
        tasks = PILOT_CASES
    else:
        # Put anchors first to ensure early validation.
        tasks = tuple(PILOT_CASES) + tuple(
            (p, c) for p in H2_PRICES for c in BATTERY_COSTS_EUR_PER_MWH
            if (p, c) not in PILOT_CASES
        )

    new_runs = 0
    df = None
    for p, cost in tasks:
        k = key(p, cost)
        if k in rows:
            continue
        if df is None:
            df = load_data()
        print(f"[{len(rows)+1:3d}/108] £{p:g}/kg | battery €{cost:,}/MWh",
              flush=True)
        row = solve_case(df, p, cost)
        append_result(row)
        rows[k] = row
        new_runs += 1
        print(f"    H={float(row['electrolyser_mw']):.3f} MW | "
              f"B={float(row['battery_mw']):.3f} MW | "
              f"class={row['investment_class']} | "
              f"value=£{float(row['annual_incremental_gbp'])/1e6:.3f}m/y",
              flush=True)

    validate_anchors(rows)
    print(f"\nSaved: {RESULTS} ({len(rows)}/108 rows)", flush=True)
    if args.pilot:
        print("PILOT COMPLETE. Run again WITHOUT --pilot to finish the map.",
              flush=True)
    else:
        assert len(rows) == 108, "Missing classification scenarios"
        generate_figure(rows)


if __name__ == "__main__":
    main()
