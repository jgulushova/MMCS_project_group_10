"""

The pilot solves four anchor scenarios. The second command
resumes from those results and completes all 60 scenarios.
Needs joint_with_solar_m2.py in the same folder.

A separate, isolated copy of the validated LP varies only the electrolyser
CAPEX multiplier and leaves the original core model untouched, 2020-2025, zero new solar.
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
from joint_with_solar_m2 import solve_joint

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "output"
FIGURES = OUTPUT / "report_figures"
RESULTS = OUTPUT / "investment_classification_map_m2.csv"

CAPEX_MULTIPLIERS = (0.50, 0.75, 1.00, 1.25, 1.50)
BATTERY_COSTS_EUR_PER_MWH = (
    5_000, 10_000, 15_000, 20_000, 25_000, 35_000,
    50_000, 75_000, 100_000, 150_000, 200_000, 288_000,
)

# These four first runs test our reference and the battery-cost transition.
PILOT_CASES = (
    (1.00, 288_000),  # validated base case
    (1.00, 20_000),  # battery below break-even
    (1.00, 25_000),  # battery above break-even
    (0.50, 288_000), # discounted electrolyser CAPEX
)

CAPACITY_TOL_MW = 0.1

FIELDNAMES = (
    "electrolyser_capex_multiplier",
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


def key(multiplier: float, battery_cost: float):
    return (round(float(multiplier), 3), round(float(battery_cost)))


def existing_results():
    """Read completed rows so interrupted runs can be resumed."""
    found = {}
    if not RESULTS.is_file():
        return found

    with RESULTS.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != FIELDNAMES:
            raise ValueError(
                "Existing M2 CSV has different columns. Keep it as a backup "
                "and remove/rename that CSV before a fresh run."
            )
        for row in reader:
            k = key(row["electrolyser_capex_multiplier"],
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


def solve_case(df: pd.DataFrame, multiplier: float, battery_cost: int):
    cfg = ModelConfig()
    cfg.tier = "1"                   # zero solar by construction
    cfg.solar_mwp = 0.0
    cfg.hydrogen_price_per_kg = 9.5
    cfg.electrolyser_capex_multiplier = float(multiplier)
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
        "electrolyser_capex_multiplier": multiplier,
        "battery_cost_eur_per_mwh": battery_cost,
        "electrolyser_mw": f"{max(0.0, H):.8f}",
        "battery_mw": f"{max(0.0, B):.8f}",
        "annual_incremental_gbp": f"{net:.6f}",
        "hydrogen_tonnes_per_year": f"{float(sol['hydrogen_tonnes']):.6f}",
        "investment_class": classify(H, B),
        "solve_seconds": f"{elapsed:.3f}",
    }


def validate_anchors(rows: dict):
    ref = rows.get(key(1.00, 288_000))
    if ref:
        assert abs(float(ref["electrolyser_mw"]) - 87.793228678) < 0.05
        assert float(ref["battery_mw"]) < CAPACITY_TOL_MW
        assert abs(float(ref["annual_incremental_gbp"]) - 15_104_796.6723) < 10
        print("M2 BASE CASE REPRODUCED: PASSED", flush=True)
    low, high = rows.get(key(1.00, 20_000)), rows.get(key(1.00, 25_000))
    if low and high:
        assert float(low["battery_mw"]) >= CAPACITY_TOL_MW
        assert float(high["battery_mw"]) < CAPACITY_TOL_MW
        print("M2 BATTERY THRESHOLD: PASSED", flush=True)
    cheap = rows.get(key(0.50, 288_000))
    if cheap:
        assert float(cheap["electrolyser_mw"]) > 0
        assert float(cheap["battery_mw"]) < CAPACITY_TOL_MW
        print("M2 CHEAPER ELECTROLYSER CONTROL: PASSED", flush=True)


def cell_edges(centres, log_scale=False):
    v = np.asarray(centres, dtype=float)
    if log_scale:
        mids = np.sqrt(v[:-1] * v[1:])
        return np.r_[v[0] ** 2 / mids[0], mids, v[-1] ** 2 / mids[-1]]
    mids = (v[:-1] + v[1:]) / 2
    return np.r_[v[0] - (mids[0] - v[0]), mids,
                 v[-1] + (v[-1] - mids[-1])]


def generate_figure(rows):
    """Plot exactly the completed 5x12 discrete classification grid."""
    if len(rows) != len(ALL_CASES):
        print(f"Figure not yet generated: {len(rows)}/60 cases complete.",
              flush=True)
        return

    values = np.empty((len(BATTERY_COSTS_EUR_PER_MWH), len(CAPEX_MULTIPLIERS)))
    for j, cost in enumerate(BATTERY_COSTS_EUR_PER_MWH):
        for i, price in enumerate(CAPEX_MULTIPLIERS):
            values[j, i] = CLASS_TO_ID[rows[key(price, cost)]["investment_class"]]

    # Categorical colours; no interpolation between discrete optimisations.
    cmap = ListedColormap(["#e7e7e7", "#2274b5", "#f3a03c", "#8054a5"])
    norm = BoundaryNorm(np.arange(-0.5, 4.5, 1), 4)
    fig, ax = plt.subplots(figsize=(11.0, 7.2))
    ax.pcolormesh(
        cell_edges(CAPEX_MULTIPLIERS),
        cell_edges(BATTERY_COSTS_EUR_PER_MWH, log_scale=True),
        values, cmap=cmap, norm=norm, shading="flat",
        edgecolors="white", linewidth=0.6,
    )
    ax.set_yscale("log")
    ax.set_xticks(CAPEX_MULTIPLIERS)
    ax.set_xticklabels([f"{v:.0%}" for v in CAPEX_MULTIPLIERS])
    ax.set_yticks(BATTERY_COSTS_EUR_PER_MWH)
    ax.set_yticklabels([f"€{int(c/1000):,}k" for c in BATTERY_COSTS_EUR_PER_MWH])
    ax.minorticks_off()
    ax.set_xlabel("Electrolyser CAPEX (fraction of £2.01m/MW)")
    ax.set_ylabel("Battery CAPEX (€ per MWh installed; log scale)")
    ax.set_title("Optimal investment regime | six-year demand-first model")
    ax.plot(1.00, 288_000, marker="*", markersize=18,
            markerfacecolor="white", markeredgecolor="black",
            markeredgewidth=1.4, zorder=5)
    ax.annotate("Base case\nH 87.79 MW; B 0 MW",
                (1.00, 288_000), xytext=(-18, -12),
                textcoords="offset points", ha="right", va="top",
                fontsize=9, color="black")

    handles = [Patch(facecolor=cmap(i), label=name)
               for name, i in CLASS_TO_ID.items()]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.19),
              ncol=4, frameon=False, fontsize=9)
    fig.text(0.5, 0.005,
             "Zero new solar; 2020–2025; lecturer prices; £9.50/kg H₂; 5,000 t/year cap. "
             "Battery result depends on daily dispatch and assumed costs.",
             ha="center", fontsize=8, color="#555555")
    fig.subplots_adjust(bottom=0.23, left=0.16, right=0.98, top=0.91)
    FIGURES.mkdir(parents=True, exist_ok=True)
    for extension in ("png", "svg"):
        path = FIGURES / f"10_investment_classification_map_m2.{extension}"
        fig.savefig(path, dpi=240, bbox_inches="tight")
        print(f"Saved: {path}", flush=True)
    plt.close(fig)

    cats = pd.Series([r["investment_class"] for r in rows.values()]).value_counts()
    print("\n===== NUMBER OF GRID CELLS PER INVESTMENT CLASS =====")
    for name in CLASS_TO_ID:
        print(f"  {name:<22} {int(cats.get(name, 0))}")
    print("M2 INVESTMENT CLASSIFICATION MAP: COMPLETED", flush=True)


ALL_CASES = {key(p, c) for p in CAPEX_MULTIPLIERS for c in BATTERY_COSTS_EUR_PER_MWH}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true",
                        help="Solve the four anchor cases only, then stop")
    args = parser.parse_args()

    OUTPUT.mkdir(parents=True, exist_ok=True)
    rows = existing_results()
    print("\n===== M2 INVESTMENT CLASSIFICATION MAP =====")
    print("Six-year demand-first | 0 MWp solar | lecturer electricity prices")
    print(f"Already saved: {len(rows)} / 60 scenarios", flush=True)

    if args.pilot:
        tasks = PILOT_CASES
    else:
        # Put anchors first to ensure early validation.
        tasks = tuple(PILOT_CASES) + tuple(
            (p, c) for p in CAPEX_MULTIPLIERS for c in BATTERY_COSTS_EUR_PER_MWH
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
        print(f"[{len(rows)+1:3d}/60] electrolyser CAPEX {p:.0%} | battery €{cost:,}/MWh",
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
    print(f"\nSaved: {RESULTS} ({len(rows)}/60 rows)", flush=True)
    if args.pilot:
        print("PILOT COMPLETE. Run again WITHOUT --pilot to finish the map.",
              flush=True)
    else:
        assert len(rows) == 60, "Missing classification scenarios"
        generate_figure(rows)


if __name__ == "__main__":
    main()
