
"""
Run MMCS Tier 2A project scripts in dependency order.

Usage:
    python3 run_all.py --dry-run
    python3 run_all.py --mode tests
    python3 run_all.py
    python3 run_all.py --mode full

Automatically backs up output/ before running.
Does not modify the original optimisation scripts.

"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys

from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent


# ==========================================
# 1. VALIDATION TESTS
# ==========================================

TESTS = [
    "test_battery_physics.py",
    "test_market_dispatch_toy.py",
    "test_demand_first_toy.py",
]


# ==========================================
# 2. INPUT PRICE SCENARIOS
# ==========================================

DATA_AND_PRICES = [
    "compare_electricity_prices.py",
    "market_linked_hydrogen_prices.py",
]


# ==========================================
# 3. CORE RESULTS AND SENSITIVITIES
# ==========================================

CORE_RESULTS = [
    "final_price_scenario_tables.py",
    "scottish_solar_benchmark_test.py",
    "investment_strategy_comparison.py",
    "hydrogen_price_sensitivity.py",
    "hydrogen_offtake_sensitivity.py",
    "run_market_linked_comparison.py",
    "hydrogen_annual_profitability.py",
    "hydrogen_year_robustness_normalised.py",
    "sustainability_displacement_summary.py",
    "hydrogen_shortfall_penalty.py",          # Contract-risk extension: shortfall penalties
]


# ==========================================
# 4. PROFESSOR-REQUESTED ANALYSES (M1/M2/M4/M5)
# ==========================================

PROFESSOR_ANALYSES = [
    "investment_classification_map.py",       # M1: H2 price x battery CAPEX
    "investment_classification_map_m2.py",    # M2: electrolyser x battery CAPEX
    "hydrogen_equivalent_price_m4.py",        # M4: electricity opportunity value
    "hydrogen_generation_share_m5.py",        # M5: annual generation share
]


# ==========================================
# 5. EXTENDED SENSITIVITIES
# ==========================================

EXTRA_SENSITIVITIES = [
    "solar_investment_tornado.py",
    "battery_break_even_sensitivity.py",
    "electrolyser_operating_rules_pilot.py",
    "electrolyser_operating_rules_six_years.py",
    "electrolyser_minimum_runtime_sensitivity.py",
    "wind_double_counting_audit.py",
    "wind_inclusion_investment_sensitivity.py",
]


# ==========================================
# 6. FINAL FIGURES
# ==========================================

FIGURES = [
    "report_figures_generator.py",
]


def copy_figures_into_output():

    # The existing generator writes to the
    # root report_figures/ folder.
    #
    # Copy its results into output/report_figures/
    # to preserve the user's existing organisation.

    source = ROOT / "report_figures"

    if not source.is_dir():
        return

    target = ROOT / "output" / "report_figures"

    target.mkdir(
        parents=True,
        exist_ok=True
    )

    count = 0

    for image in source.iterdir():

        if (
            image.is_file()
            and image.name[:2].isdigit()
            and image.suffix.lower() in {".png", ".svg"}
        ):

            shutil.copy2(
                image,
                target / image.name
            )

            count += 1

    print(
        f"Copied {count} report images into {target}",
        flush=True
    )


def main():

    parser = argparse.ArgumentParser(
        description="MMCS Tier 2A project runner"
    )

    parser.add_argument(
        "--mode",
        choices=["tests", "core", "full"],
        default="core"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show the execution order without running"
    )

    args = parser.parse_args()


    # ======================================
    # 6. CHOOSE EXECUTION MODE
    # ======================================

    if args.mode == "tests":

        steps = TESTS

    else:

        steps = (
            DATA_AND_PRICES
            + TESTS
            + CORE_RESULTS
            + PROFESSOR_ANALYSES
        )

        if args.mode == "full":
            steps += EXTRA_SENSITIVITIES
            steps += ["electrolyser_minrun_renewable_six_years.py"]

        steps += FIGURES


    print(
        f"\nMMCS Tier 2A | Mode: {args.mode}"
    )

    print(
        f"Scripts to run: {len(steps)}"
    )

    print(
        f"Project folder: {ROOT}\n"
    )

    for i, filename in enumerate(steps, 1):
        suffix = " --extended" if filename == "electrolyser_minrun_renewable_six_years.py" else ""
        print(f"{i:02d}. {filename}{suffix}")


    # ======================================
    # 7. OPTIONAL DRY RUN
    # ======================================

    if args.dry_run:

        print(
            "\nDRY RUN ONLY: no files changed."
        )

        return 0


    # ======================================
    # 8. CHECK FILES EXIST
    # ======================================

    missing = [
        name
        for name in steps
        if not (ROOT / name).is_file()
    ]

    if missing:

        print(
            "Missing scripts: "
            + ", ".join(missing)
        )

        return 1


    data_file = (
        ROOT
        / "cleaned_data"
        / "tier2_model_inputs_2020_2025.csv"
    )

    if not data_file.is_file():

        print(
            f"Missing cleaned dataset: {data_file}"
        )

        return 1


    if args.mode != "tests":

        ofgem_file = (
            ROOT
            / "data_inputs"
            / "ofgem_monthly_prices.csv"
        )

        if not ofgem_file.is_file():

            print(
                f"Missing Ofgem input: {ofgem_file}"
            )

            return 1


    # ======================================
    # 9. BACK UP EXISTING RESULTS
    # ======================================

    output_dir = ROOT / "output"

    if output_dir.is_dir():

        backup_root = ROOT / "backups"

        backup_root.mkdir(
            exist_ok=True
        )

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        destination = (
            backup_root
            / f"output_before_{args.mode}_{timestamp}"
        )

        shutil.copytree(
            output_dir,
            destination
        )

        print(
            "\nOriginal output backed up to:",
            destination,
            flush=True
        )

    else:

        output_dir.mkdir(
            parents=True,
            exist_ok=True
        )


    # ======================================
    # 10. EXECUTE THE SCRIPTS
    # ======================================

    for index, filename in enumerate(steps, 1):

        script_path = ROOT / filename

        print(
            f"\n[{index}/{len(steps)}] "
            f"RUNNING {filename}",
            flush=True
        )

        try:

            command = [sys.executable, "-u", str(script_path)]
            if filename == "electrolyser_minrun_renewable_six_years.py":
                command.append("--extended")

            subprocess.run(
                command,
                cwd=ROOT,
                check=True
            )

        except subprocess.CalledProcessError as error:

            print(
                f"\nSTOPPED: {filename}"
            )

            print(
                f"Exit code: {error.returncode}"
            )

            print(
                "Previous outputs are backed up "
                "in backups/."
            )

            return error.returncode or 1


        if filename == "report_figures_generator.py":

            copy_figures_into_output()


    # ======================================
    # 11. SUCCESS MESSAGE
    # ======================================

    print(
        "\nALL REQUESTED SCRIPTS "
        "COMPLETED SUCCESSFULLY."
    )

    print(
        "Current results: output/"
    )

    print(
        "Previous results: backups/"
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
