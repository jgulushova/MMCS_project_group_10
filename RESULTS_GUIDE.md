# MMCS Tier 2A — Results Guide

**Renewable Energy Investment Project**

## 1. Purpose of this document

This guide helps the team locate the final model results, identify the correct source files, and decide which findings to include in the technical report and presentation.

The models use 2,192 daily observations covering 2020–2025, combining lecturer-provided electricity data and ERA5 solar irradiation.

**Important:** Financial figures are average annual modelled incremental net contributions unless stated otherwise. They are not guaranteed project profits or cash flows.

Always identify the electricity-price scenario and dispatch framework when reporting a result.

---

## 2. The main result — Tier 1

**Primary scenario:** Original lecturer electricity prices, demand-first dispatch, £9.50/kg hydrogen, maximum hydrogen sales of 5,000 tonnes/year.

| Measure | Result |
|---|---|
| Optimal electrolyser capacity | 87.79 MW |
| Optimal battery capacity | 0 MW |
| Additional solar capacity | 0 MWp |
| Annual hydrogen production | 3,463.49 tonnes |
| Annual incremental net contribution | £15.105 million |
| Annual residual demand served | 2.557 TWh |
| Share of residual demand served | 11.97% |
| Renewable generation curtailed | 25.76% |

**Source files:**
- `output/final_price_scenario_comparison.csv`
- `output/final_price_scenario_energy.csv`

**CSV filters:** `price_scenario = lecturer_original`, `dispatch = demand_first`, `grid_scenario = uncapped`, `solar_mwp = 0`.

**Report sections:** Executive summary, Tier 1 results, operational performance.

**Interpretation:** Under the assumed hydrogen selling price and offtake agreement, hydrogen electrolysis adds positive modelled economic value. The battery is not selected at its assumed cost.

---

## 3. Tier 2A — Does investing in solar improve the result?

### Demand-first dispatch

| Solar capacity | Additional annual value — Lecturer prices | Additional annual value — Ofgem-scaled prices |
|---|---:|---:|
| 0 MWp | £0 | £0 |
| 60.1 MWp | −£1.045m | +£0.729m |
| 98 MWp | −£1.730m | +£1.162m |
| 500 MWp | −£9.954m | +£4.729m |
| 1,000 MWp | −£21.448m | +£7.593m |

**Source:** `output/final_price_scenario_comparison.csv`

Use the `solar_net_gain_gbp` column. This compares each solar investment with the reoptimised zero-solar configuration under the same electricity prices and dispatch assumptions.

**Report sections:** Tier 2A results, marginal benefits, investment recommendation.

**Key finding:** Solar is unattractive under the original lecturer prices over the tested capacities but attractive under the Ofgem-scaled sensitivity.

**Important:** The largest tested capacity, 1,000 MWp, is not a proven global optimum or a verified feasible project size.

### Alternative market-dispatch results

Under Ofgem-scaled prices with the illustrative 1,125 MW export limit:

- 0 MWp solar: 44.20 MW electrolyser; £15.394m/year incremental net contribution.
- 98 MWp solar: 44.97 MW electrolyser; £19.168m/year incremental net contribution.
- Additional value from 98 MWp solar: **£3.774m/year**.
- Battery remains at 0 MW.

**Source:** `output/final_price_scenario_comparison.csv`

**CSV filters:** `price_scenario = ofgem_monthly_scaled`, `dispatch = market`, `grid_scenario = illustrative_1125_MW`.

**Report section:** Alternative operating framework.

Market exports are not equivalent to electricity serving residual demand. The two dispatch frameworks have different baseline definitions.

---

## 4. Electricity-price investigation

| Electricity-price dataset | Mean price |
|---|---:|
| Lecturer's original daily electricity prices | £47.55/MWh |
| Ofgem GB day-ahead monthly benchmark | £105.60/MWh |

**Source files:**
- `output/electricity_monthly_comparison.csv`
- `output/electricity_annual_comparison.csv`

**Figure:** `output/electricity_price_comparison.png`

**Report sections:** Data and price assumptions; sensitivity and uncertainty.

The Ofgem scenario scales the lecturer's daily prices to match Ofgem monthly averages.

The datasets need not represent identical wholesale electricity products. The Ofgem case is a sensitivity, not a correction that proves the lecturer data wrong.

---

## 5. Hydrogen commercial sensitivities

| Sensitivity | Important finding | Source CSV |
|---|---|---|
| Hydrogen price | At £3/kg no electrolyser is built; at £9.50/kg 87.79 MW is selected | `output/hydrogen_price_sensitivity.csv` |
| Hydrogen offtake | A 1,000-tonne cap selects 18.84 MW; a 10,000-tonne cap selects 185.84 MW | `output/hydrogen_offtake_sensitivity.csv` |
| Fixed versus market-linked hydrogen | Fixed: £15.105m/year; illustrative indexed: £18.310m/year | `output/hydrogen_annual_market_linked_comparison.csv` |
| Historical profitability | Individual years have substantially different contributions | `output/hydrogen_annual_net_profitability.csv` |

**Report sections:** Hydrogen investment, commercial assumptions, sensitivity and risk.

The base-case 5,000-tonne annual offtake cap is an assumed commercial arrangement, not evidence of a signed contract.

The market-linked hydrogen prices are constructed scenarios rather than observed hydrogen transaction prices.

### Year-exclusion robustness

| Price scenario | All years | Excluding 2022 | Excluding 2020 |
|---|---:|---:|---:|
| Fixed £9.50/kg | £15.105m | £12.366m | £13.712m |
| Original market-linked | £18.310m | £3.959m | £23.128m |
| Market-linked, re-normalised | £18.310m | £9.400m | £18.106m |

**Source:** `output/hydrogen_year_robustness_normalised.csv`

**Report section:** Historical robustness and risk.

Removing 2022 changes both market-linked hydrogen price observations and historical weather/demand conditions. Re-normalising the remaining hydrogen prices to £9.50/kg reduces, but does not eliminate, the deterioration in modelled value.

---

## 6. Electrolyser operating rules

### Six-year comparison

| Scenario | Electrolyser | Annual net contribution |
|---|---:|---:|
| Flexible 0–100%, renewable-only | 87.79 MW | £15.105m |
| Off or 20–100%, renewable-only | 88.02 MW | £15.045m |
| Always on at ≥20%, grid purchases permitted | 38.79 MW | £31.729m |

**Source:** `output/electrolyser_operating_rules_six_years.csv`

**Report sections:** Model validation and operational limitations.

Enforcing a minimum 20% operating load when the electrolyser is on reduces the renewable-only objective by approximately **£60,189/year**, or 0.40%.

The always-on scenario buys approximately 187,280 MWh/year of grid electricity, representing about 67% of its hydrogen electricity input. It should not be presented as entirely renewable hydrogen.

### Minimum-run-time sensitivity

**Source:** `output/electrolyser_minimum_runtime_2025.csv`

The 3-, 5- and 7-day minimum-run cases were tested on 2025 with grid purchasing allowed.

These runs used a 0.5% MIP optimality-gap tolerance. Small objective differences should not be interpreted as evidence that longer minimum run times improve profitability.

---

## 7. Battery storage and break-even

At the assumed battery CAPEX of **€288,000/MWh**, the model consistently selects zero battery capacity in the tested historical scenarios.

Approximate first-build CAPEX thresholds:

| Scenario | Approximate threshold |
|---|---:|
| Demand-first, lecturer prices | €22,088/MWh |
| Demand-first, Ofgem prices | €50,699/MWh |
| Market dispatch, Ofgem prices | €26,267/MWh |

**Source files:**
- `output/battery_break_even_summary.csv`
- `output/battery_break_even_all_runs.csv`
- `output/demand_first_toy_validation.csv`

**Report sections:** Battery investment, economic limits, model validation.

These are conditional numerical thresholds under the daily-resolution model, not universal battery market break-even prices.

The demand-first toy test also demonstrates that positive battery capacity is selected when modelled price spreads are sufficiently high.

---

## 8. Wind-generation inclusion uncertainty

The supplied national generation totals include national wind generation, but the input data do not establish whether the separate client wind farm is included in those totals.

| Residual-demand interpretation | Electrolyser, zero solar | Annual incremental net contribution |
|---|---:|---:|
| Original model | 87.79 MW | £15.105m |
| Embedded-wind lower bound | 102.25 MW | £10.664m |
| Embedded-wind upper bound | 103.46 MW | £9.893m |

**Source files:**
- `output/wind_double_counting_audit_observed_days.csv`
- `output/wind_inclusion_investment_sensitivity.csv`

**Report sections:** Data, model limitations and uncertainty.

The alternative interpretation substantially affects hydrogen investment economics. However, the conclusion about the sign of the 98 MWp solar investment benefit remains unchanged under the tested lecturer and Ofgem price cases.

The correct dataset interpretation remains subject to clarification.

---

## 9. Financial analysis

**Source:** `output/final_price_scenario_financial.csv`

Important columns:
- `total_capex_gbp`
- `annual_incremental_gbp`
- `solar_net_gain_gbp`
- `indicative_simple_payback_years`
- `annualised_net_value_percent_of_capex`

Example Ofgem-price results:

| Investment and dispatch | CAPEX | Indicative payback |
|---|---:|---:|
| Demand-first, zero solar | £176.46m | 6.39 years |
| Demand-first, 1,000 MWp solar | £838.81m | 11.26 years |
| Market dispatch, zero solar | £88.85m | 4.09 years |
| Market dispatch, 1,000 MWp solar | £750.31m | 7.80 years |

**Report sections:** Financial evaluation, investment recommendation.

The payback calculations are indicative proxies using modelled operating contribution before annualised capital recovery. They are not discounted cash-flow calculations.

### Comparison against simpler strategies

**Source:** `output/investment_strategy_comparison.csv`

Compares solar-only, hydrogen-only and jointly optimised investments.

**Report section:** Why joint optimisation is useful.

Joint optimisation can generate an additional integration benefit. This is not automatically evidence of reduced financial risk or a hedge.

---

## 10. Sustainability

Under demand-first dispatch:

| Solar investment | Hydrogen produced | Conditional gross fossil-H₂ emissions reference |
|---|---:|---:|
| 0 MWp | 3,463.49 tonnes/year | 34.63–41.56 kt CO₂e/year |
| 98 MWp | Approximately 3,489 tonnes/year | 34.89–41.87 kt CO₂e/year |

**Source:** `output/sustainability_displacement_scenarios.csv`

**Report section:** Sustainability and environmental implications.

Calculation assumes that modelled hydrogen displaces an equivalent mass of hydrogen produced from unabated natural gas, using an illustrative 10–12 kg CO₂e/kg hydrogen emissions factor.

This is **not a verified net lifecycle emissions reduction**.

---

## 11. Sensitivity tornado charts

**Source files:**
- `output/solar_tornado_all_runs.csv`
- `output/solar_tornado_ranges.csv`

Reference scenario: 98 MWp solar, Ofgem-scaled prices, demand-first dispatch.

- Total portfolio annual net contribution: **£16.266m**.
- Additional solar annual net benefit: **£1.162m**.

The analysis varies hydrogen sale price, hydrogen offtake, electricity-price benchmark, electrolyser CAPEX, solar CAPEX, discount rate and solar performance ratio.

**Report sections:** Sensitivity analysis, risk and investment recommendation.

Hydrogen price and offtake dominate the variation in total portfolio value. The electricity-price benchmark strongly influences whether the new solar investment adds value.

---

## 12. Figures available for the report

The final report figures are stored in `output/report_figures/`.

| Figure | Filename | Suggested use |
|---|---|---|
| Seasonal renewable availability | `01_monthly_wind_vs_solar.png` | Data and complementary generation |
| Solar investment and marginal value | `02_solar_marginal_value.png` | Tier 2A and diminishing marginal returns |
| Hydrogen offtake sensitivity | `03_offtake_and_electrolyser.png` | Commercial assumptions |
| Hydrogen annual profitability | `04_hydrogen_annual_profitability.png` | Historical risk |
| Hydrogen year robustness | `05_hydrogen_year_robustness.png` | Risk and sensitivity |
| Hydrogen and solar integration | `06_hydrogen_solar_integration.png` | Joint optimisation |
| Investment CAPEX and payback | `07_investment_capex_and_payback.png` | Financial analysis |
| Demand-first vs market dispatch | `08_dispatch_comparison.png` | Alternative frameworks |
| M1 classification map | `09_investment_classification_map.png` | Hydrogen vs battery decision |
| M2 classification map | `10_investment_classification_map_m2.png` | Electrolyser vs battery cost |
| M4 hydrogen-equivalent price | `11_hydrogen_equivalent_electricity_price.png` | Value of electricity as hydrogen |
| Contract shortfall penalties | `12_hydrogen_contract_penalties.png` | Contract risk (professor's extension) |

Additional figures in `output/` include:
- `electricity_price_comparison.png`
- `tornado_portfolio_98MWp.png`
- `tornado_solar_gain_98MWp.png`

SVG versions may also be used for higher-quality report graphics.

Choose figures that support the main argument within the ten-page report limit.

---

## 13. Model validation

The main validation evidence includes:

- Agreement between the hydrogen optimisation and an independent SciPy calculation.
- Demand-first toy tests: 4/4 passed.
- Market-dispatch toy tests.
- Battery efficiency and state-of-charge checks.
- Monthly electricity-price reconstruction checks.
- Reproduction of original baseline results in the 42-scenario comparison.
- Electrolyser minimum-load feasibility checks.

**Source:** `output/demand_first_toy_validation.csv` and the active validation scripts.

An optimal Xpress status confirms optimality for the specified formulation; it does not verify the real-world accuracy of assumptions.

---

## 14. Important reporting rules

1. **Always identify lecturer prices as the primary case** and Ofgem-scaled prices as a sensitivity.
2. **Always specify demand-first or market dispatch.** Their economic baselines are different.
3. Do not call market electricity exports residual demand served.
4. Do not claim 1,000 MWp is an unconstrained optimal or feasible solar capacity.
5. Do not call assumed hydrogen offtake a signed contract.
6. Do not describe grid-purchased hydrogen as fully renewable without evidence.
7. Do not describe the current historical scenario optimisation as a fully implemented two-stage stochastic programme.
8. Do not call modelled annual net contribution accounting profit.
9. Do not claim conditional gross CO₂e displacement is verified lifecycle emissions savings.
10. Clearly distinguish tested assumptions, sourced inputs and model outputs.

For the detailed assumptions register and citations, refer to:

`report_docs/ASSUMPTIONS_AND_SUSTAINABILITY_AUDIT.md`

---

**Primary team reference:** When there is uncertainty about a reported investment result, check `output/final_price_scenario_comparison.csv` first, followed by the specialised sensitivity CSV and the underlying model script.


## 15. Hydrogen delivery commitments and shortfall penalties (contract-risk extension)

The base model only limits annual hydrogen sales to 5,000 tonnes; it never requires delivery. The 5,000 t is fully met in only 2 of the 6 years (2022 and 2025; 1,780 t in 2024). The extension, suggested by the professor after the presentation, turns the limit into a promise: each kg not delivered below the contract costs a penalty. It also lets the model choose the promised volume, between 0 and 10,000 t a year.

**Fixed 5,000 t commitment** (lecturer prices, demand first, no new solar):

| Penalty (£/kg) | Electrolyser (MW) | Average delivered (t/year) | Average shortfall (t/year) | Worst-year shortfall (t) | Penalty paid (£m/year) | Incremental contribution (£m/year) |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 87.79 | 3,463 | 1,537 | 3,220 | 0.000 | 15.105 |
| 2 | 106.51 | 3,805 | 1,195 | 2,855 | 2.389 | 12.217 |
| 5 | 106.51 | 3,805 | 1,195 | 2,855 | 5.973 | 8.633 |
| 9.50 | 133.92 | 4,097 | 903 | 2,326 | 8.575 | 3.346 |

A penalty makes it worth building a larger electrolyser to catch more surplus in calm years, but the shortfall never disappears: in 2024 there are only 51 surplus days. The investment still adds value even when every missing kg is refunded at the full price.

**Optimised contract volume:**

| Penalty (£/kg) | Promised (t/year) | Delivered (t/year) | Electrolyser (MW) | Incremental contribution (£m/year) |
|---:|---:|---:|---:|---:|
| 1 | 10,000 (upper bound) | 6,793 | 185.84 | 23.713 |
| 2 | 10,000 (upper bound) | 6,793 | 185.84 | 20.505 |
| 5 | 10,000 (upper bound) | 7,697 | 245.48 | 12.085 |
| 6 | 9,506 | 7,310 | 230.17 | 9.822 |
| 7 | 8,947 | 6,877 | 213.71 | 7.707 |
| 8 | 7,961 | 6,110 | 185.66 | 5.747 |
| 9 | 6,612 | 5,050 | 147.97 | 4.019 |
| 9.50 | 3,536 | 3,340 | 131.52 | 3.435 |

**Interpretation:** while the penalty is below the net value of hydrogen (about £9.38/kg), over-promising pays, because a missed kg costs less than a delivered kg earns. A buyer would therefore insist on a penalty close to the hydrogen price. At that level the optimal promise drops sharply to about 3,540 t a year, which supports the "fixed price, flexible volume" recommendation. Results at £1–5/kg sit on the tested 10,000 t upper bound, so they are bounded, not unconstrained, optima.

**Files:** `hydrogen_contract_model.py`, `hydrogen_shortfall_penalty.py`, `output/hydrogen_shortfall_penalty.csv`, `output/hydrogen_optimal_contract.csv`, `output/report_figures/12_hydrogen_contract_penalties.png`.

**Validation:** the zero-penalty run reproduces the original £15,104,796.67 and 87.793 MW. The script also checks the penalty arithmetic, a lower bound on the value (keeping the baseline plant is always allowed), and that the value never rises with the penalty. All scenarios were also reproduced exactly with an independent SciPy/HiGHS formulation. The penalty levels are illustrative: perfect foresight and annual accounting are assumed, rather than a negotiated contract.
