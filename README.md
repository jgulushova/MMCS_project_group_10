# MMCS 2026–27 — Group 10: Renewable Energy Investment Optimisation (Tier 1 and Tier 2A)

Erblina Bunjaku, Javahir Gulushova, Richard Mugisha, Sam Muir

This project decides what a new Scottish wind farm should invest in to use its surplus electricity: an electrolyser (hydrogen), a battery, and/or new solar PV. The models are linear programmes (and one mixed-integer extension) written in Python with the FICO Xpress solver. They use 2,192 daily observations from 1 January 2020 to 31 December 2025.

- **Tier 1** = the Tier 2A model with new solar set to 0 MWp.
- **Tier 2A** adds new solar generation, using ERA5 satellite irradiation for Crimond (57.5°N, 2.0°W).
- **Two dispatch rules** are compared. In *demand first* (the base case), wind serves residual demand first and only the surplus can be stored, turned into hydrogen or curtailed. In *market dispatch*, every MWh can be sold, turned into hydrogen, stored or curtailed, whichever earns most.
- **Two price sets** are compared: the lecturer's daily prices (base case) and an Ofgem-scaled version, in which each month is rescaled to Ofgem's published monthly average.

## Requirements

- Python 3.10 or later
- The packages in `requirements.txt`: `python3 -m pip install -r requirements.txt`
- A valid FICO Xpress licence. The free community licence is too small for the six-year models.

## How to run

Run all commands from this folder.

| Command | What it does |
| --- | --- |
| `python3 run_all.py --dry-run` | Lists the steps without running anything |
| `python3 run_all.py --mode tests` | Runs the three validation tests |
| `python3 run_all.py` | Core run: all main analyses, M1, M2, M4, M5 and the contract-risk extension |
| `python3 run_all.py --mode full` | Core run plus the longer sensitivity models, including the M3 minimum-run MILP |

Before each run, `run_all.py` backs up `output/` to `backups/`. It stops at the first script that fails. The full mode takes much longer, because M3 is a mixed-integer model.

## Main files

| File | Purpose |
| --- | --- |
| `tier2a_model.py` | Configuration, data loading, baseline check and cost assumptions |
| `joint_with_solar.py` | Main demand-first model: electrolyser, battery and solar |
| `market_dispatch_model.py` | Market-dispatch model |
| `joint_market_linked_hydrogen.py` | Variant with a time-varying hydrogen price |
| `hydrogen_contract_model.py` | Contract-risk extension: annual delivery promise with a shortfall penalty |
| `hydrogen_shortfall_penalty.py` | Runs the penalty and optimised-contract scenarios (Figure 12) |
| `final_price_scenario_tables.py` | 42 labelled investment scenarios across prices, dispatch and solar sizes |
| `solar_investment_tornado.py` | One-at-a-time sensitivity (tornado) |
| `investment_classification_map.py` | M1: hydrogen price × battery cost map (Figure 09) |
| `investment_classification_map_m2.py`, `joint_with_solar_m2.py` | M2: electrolyser cost × battery cost map (Figure 10) |
| `electrolyser_minrun_renewable_six_years.py` | M3: minimum run time of 1, 3, 5 or 7 days (MILP) |
| `hydrogen_equivalent_price_m4.py` | M4: electricity value of hydrogen against market prices (Figure 11) |
| `hydrogen_generation_share_m5.py` | M5: share of wind output used for hydrogen |
| `report_figures_generator.py` | Figures 01–08 |
| `test_*.py` | Hand-worked toy cases and battery physics checks |

The remaining scripts cover battery break-even, electrolyser operating rules, hydrogen price and offtake sensitivities, wind double-counting, sustainability and strategy comparisons. `RESULTS_GUIDE.md` maps every report table and figure to its script and output file.

## Folders

| Folder | Contents |
| --- | --- |
| `data_inputs/` | Lecturer datasets and Ofgem monthly prices |
| `raw_data_ERA5/` | ERA5 solar irradiation downloads, 2020–2026 |
| `cleaned_data/` | `tier2_model_inputs_2020_2025.csv`, the single input used by every model |
| `data_prep/` | Scripts that built the cleaned dataset (see `data_prep/README.md`) |
| `output/` | Result CSVs; figures in `output/report_figures/` |
| `report_docs/` | Assumptions register with sources, and sustainability notes |
| `cross_check_second_model/` | A second model built separately by a team member, used only as a cross-check (see its README) |

## Key results (lecturer prices, demand first, £9.50/kg hydrogen, 5,000 t/year offtake)

- Optimal electrolyser 87.79 MW, no battery, no new solar: £15.105m a year of incremental contribution after annualised capital costs (CAPEX £176.5m; simple payback about 6.4 years).
- A battery is only built below about €20,000–25,000 per MWh, against €288,000 assumed today (M1, M2).
- 98 MWp of solar changes the annual value by −£1.73m at lecturer prices and +£1.16m at Ofgem-scaled prices.
- Requiring the electrolyser to run for at least 3 days once started cuts the value to £1.32m a year; 5- and 7-day rules mean nothing is built (M3).
- Contract risk: the 5,000 t contract is fully met in only 2 of the 6 years. With a penalty equal to the hydrogen price (£9.50/kg), the optimal promise is about 3,540 t a year.

Full tables, conditions and source files are in `RESULTS_GUIDE.md`.

## Limitations

- Daily rather than hourly resolution, so value from price swings within a day (mainly relevant to batteries) is not captured.
- Perfect foresight over the six historical years.
- Residual demand is constructed from the lecturer data. Whether this farm's wind is already counted in national generation is tested separately (`wind_inclusion_investment_sensitivity.py`).
- The hydrogen price, offtake volume and penalty levels are assumptions, tested across ranges rather than observed contracts.
- Annual incremental contribution is after annualised capital recovery at 5%. It is not accounting profit or free cash flow, and simple payback is not discounted payback.
