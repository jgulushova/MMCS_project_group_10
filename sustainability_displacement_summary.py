
"""MMCS Tier 2A - conditional hydrogen GHG displacement summary.

Its output is NOT a full life-cycle assessment or a verified emissions saving.
"""

from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parent

SOURCE = (
    ROOT / "output" / "final_price_scenario_comparison.csv"
)

DEST = (
    ROOT / "output" / "sustainability_displacement_scenarios.csv"
)


# IEA Global Hydrogen Review 2024, GHG emissions chapter:
# https://www.iea.org/reports/global-hydrogen-review-2024/ghg-emissions-of-hydrogen-and-its-derivatives
#
# Unabated natural-gas hydrogen:
# 10-12 kg CO2-equivalent per kg H2.
#
# This is a hypothetical fossil hydrogen counterfactual,
# NOT a quantified net lifecycle benefit for our Scottish site.

FOSSIL_REFERENCE_KGCO2E_PER_KGH2 = (10.0, 12.0)


def main() -> None:

    # ==========================================
    # 1. READ THE VALIDATED MODEL RESULTS
    # ==========================================

    if not SOURCE.is_file():
        raise FileNotFoundError(
            f"Missing {SOURCE}. "
            "Run final_price_scenario_tables.py first."
        )

    with SOURCE.open(
        newline="",
        encoding="utf-8-sig"
    ) as fh:
        rows = list(csv.DictReader(fh))

    if len(rows) != 42:
        raise AssertionError(
            f"Expected 42 validated scenarios; "
            f"found {len(rows)}"
        )

    # ==========================================
    # 2. CALCULATE HYDROGEN DISPLACEMENT
    # ==========================================

    out = []

    for r in rows:

        if (
            r["dispatch"] != "demand_first"
            or r["solar_mwp"] not in ("0.0", "98.0")
        ):
            continue

        tonnes_h2 = float(
            r["hydrogen_produced_tonnes_per_year"]
        )

        annual_h2_mwh = float(
            r["annual_hydrogen_input_mwh"]
        )

        annual_curt_mwh = float(
            r["annual_curtailed_mwh"]
        )

        # Hydrogen tonnes * emissions factor
        # = tonnes CO2e
        #
        # The conversion factors of 1000 cancel.

        low_tco2 = (
            tonnes_h2
            * FOSSIL_REFERENCE_KGCO2E_PER_KGH2[0]
        )

        high_tco2 = (
            tonnes_h2
            * FOSSIL_REFERENCE_KGCO2E_PER_KGH2[1]
        )

        # Validate hydrogen production against
        # the electricity requirement of 55.9 kWh/kg.

        assert abs(
            annual_h2_mwh * 1000 / 55.9 / 1000
            - tonnes_h2
        ) < 0.02

        out.append({
            "price_scenario":
                r["price_scenario"],

            "dispatch":
                r["dispatch"],

            "solar_mwp":
                r["solar_mwp"],

            "hydrogen_tonnes_per_year":
                f"{tonnes_h2:.6f}",

            "hydrogen_electricity_mwh_per_year":
                f"{annual_h2_mwh:.6f}",

            "curtailed_renewables_mwh_per_year":
                f"{annual_curt_mwh:.6f}",

            "gross_fossil_h2_reference_low_tco2e_per_year":
                f"{low_tco2:.3f}",

            "gross_fossil_h2_reference_high_tco2e_per_year":
                f"{high_tco2:.3f}",

            "condition": (
                "Only if this hydrogen fully replaces "
                "unabated natural-gas hydrogen; "
                "excludes electrolysis lifecycle emissions "
                "and other differences"
            ),
        })

    if len(out) != 4:
        raise AssertionError(
            f"Expected 4 solar/price cases; "
            f"found {len(out)}"
        )

    # ==========================================
    # 3. SAVE THE RESULTS
    # ==========================================

    DEST.parent.mkdir(
        exist_ok=True,
        parents=True
    )

    with DEST.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as fh:

        writer = csv.DictWriter(
            fh,
            fieldnames=list(out[0])
        )

        writer.writeheader()
        writer.writerows(out)

    # ==========================================
    # 4. PRINT THE SUMMARY
    # ==========================================

    print(
        "\n===== CONDITIONAL HYDROGEN DISPLACEMENT ====="
    )

    print(
        "NOTE: Not measured or lifecycle-net "
        "avoided emissions."
    )

    for r in out:

        print(
            f"{r['price_scenario']:22} "
            f"S={float(r['solar_mwp']):5.0f} MWp"
            f" | H2="
            f"{float(r['hydrogen_tonnes_per_year']):8,.1f} t/y"
            f" | fossil H2 reference="
            f"{float(r['gross_fossil_h2_reference_low_tco2e_per_year'])/1000:5.2f}"
            f"–"
            f"{float(r['gross_fossil_h2_reference_high_tco2e_per_year'])/1000:5.2f}"
            f" kt CO2e/y"
        )

    print(f"\nSaved: {DEST}")

    print(
        "SUSTAINABILITY SCENARIO CALCULATION: COMPLETED"
    )


if __name__ == "__main__":
    main()
