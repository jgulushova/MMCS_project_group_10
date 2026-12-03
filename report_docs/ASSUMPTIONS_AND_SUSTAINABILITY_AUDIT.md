# Tier 2A — Assumptions, evidence and sustainability audit
**Status:** Review draft, 25 November 2026. **Model unchanged.** Confirm final citations and lecturer decisions before submission.

## 1. Verified or directly supported assumptions

| Model parameter | Model value | Evidence / status | Sensitivity or qualification |
|---|---:|---|---|
| Solar CAPEX | £659,000/MWp | DESNZ-commissioned Arup 2025, Table 46: £659/kWp, 2023 real pounds | Solar CAPEX ±25% in tornado; rebase price year if making real-money claims |
| Solar total OPEX | £9,300/MWp/year | Same Arup Table 46, £9.3k/MWp/year; includes O&M, insurance, connection and use-of-system charges | Check possible omitted land rates, lease and development expenses |
| Solar project life | 38 years | Arup Table 46, medium operating period | 38-year life valid as a benchmark, not a guaranteed site life |
| Solar discount rate | 5% | Arup Table 46 medium hurdle rate also 5%; model uses simplified 5% real discount rate | Tested 3.5% and 7%; ensure cost/value base years align |
| ERA5 solar resource | `ssrd`, hourly J/m², 2020–2025 | ECMWF ERA5 data documentation | Horizontal radiation proxy; not a site-specific panel orientation study |
| Solar performance ratio | 0.80 | NREL Best Practices Handbook (2015), §6.4.1.1, typical new PV PR 0.8 ±0.1 | Already tested 0.70/0.90; 0.80 does not replace a plane-of-array engineering assessment |
| Battery energy cost | €288,000/MWh | Explicit indicative project brief input | Represents assumed purchase cost, not a vendor quotation |
| Battery duration, efficiency, usable capacity | 2 h, 90%, 60% | Explicit project brief input | Daily resolution misses intraday arbitrage and degradation |
| Electrolyser conversion | 55.9 kWh/kg | Explicit project brief input | No technology degradation or detailed part-load efficiency curve |
| Electrolyser on-state loading | 20–100% | Project brief, section on PEM operation | Current core LP can go below 20%; the separate MIP sensitivity tests compliance |
| Hydrogen benchmark value | £9.50/kg | Project brief and UK HAR1 weighted strike £241/MWh (HHV), ≈ £9.495/kg using 39.4 kWh/kg | Policy-supported strike is not guaranteed cash sale price; tested £5–£12/kg |
| €/£ conversion | £0.85 per €1 | Rounded approximation of ECB 2025 annual EUR/GBP reference average £0.85679 | Not a fixed exchange rate across the six historical years; quote the reference year |

## 2. Assumptions requiring explicit labels or further checks

| Model parameter | Current value | Assessment / action |
|---|---:|---|
| Hydrogen annual offtake | 5,000 tonnes/year | **Hypothetical annual sales-cap scenario**. UK HAR1 shows commercial projects of several to ~25 MW, but does **not** establish a specific purchaser for 5,000 t/y at this Scottish site. Production cap is tested 1,000/2,500/5,000/10,000/unlimited t. |
| Electrolyser installed CAPEX | £2.01 million/MW | Not traced to one exact contemporaneous source yet; keep as *cost assumption*. Compare to NESO PEM installed costs, taking care over £/kWe vs £/kW(H2 HHV), and construction/commissioning inclusions. CAPEX tested ±25%. |
| Electrolyser fixed O&M | 2.75% of CAPEX/year | Model parameter. Needs a comparable PEM installed-system source or an explicit assumption label. |
| Electrolyser variable O&M | £0.1227/kg H2 | Inferred from script `0.003114423*39.4`; source not confirmed. Explain cost inclusions and exclude double-counted water/compression. |
| Electrolyser project life | 25 years | Consistent with NESO 2025 green-hydrogen levelised-cost modelling lifetime. Distinguish stack replacement from full plant life. |
| Battery lifetime | 20 years | **Optimistic project-life assumption**, not validated by the NREL 2024/2025 ATB base case, which uses 15 years with maintenance/augmentation. Label clearly or add 15-year sensitivity. |
| Battery fixed O&M | **0** | Deliberate simplifying omission, **not** a validated industry estimate. NREL ATB includes fixed O&M and augmentation. A shorter life or positive O&M would further disadvantage batteries at current CAPEX; break-even price changes need recalculation if comparing with an O&M-inclusive model. |
| Solar size comparisons | 20, 50, 60.1, 98 MWp | Model sizes are DC module nameplate MWp. Published project/consent capacities can be MW AC or export figures and are not confirmed site-specific limits. |
| Wind inclusion in national generation | Unknown | The total generation file contains national wind. It does **not** establish whether the separate client wind farm is included. Report the original and embedded-wind bound sensitivity instead of declaring one interpretation proven. |
| Grid export constraint | Illustrative 1,125 MW | Derived from existing wind-farm nameplate, **not** a grid-connection agreement. Daily averages do not enforce hourly export limits. |
| Nominal/real financial consistency | Mixed source years | Solar CAPEX/OPEX are reported in **2023 real pounds**; historical prices span 2020–2025. A strict real-terms financial appraisal needs inflation/base-year harmonisation. |
| Market and demand-first baselines | Different | Do **not** compare their total electricity-service values as like-for-like avoided costs. Market exports are not the same as served residual demand. |

## 3. Sustainability metric: conditional hydrogen substitution

**Source:** IEA *Global Hydrogen Review 2024*, 'GHG emissions of hydrogen and its derivatives', gives **10–12 kg CO2-equivalent per kg H2** for hydrogen made from unabated natural gas.

**Validated demand-first reference:** six-year average hydrogen produced at S=0 is **3,463.489 tonnes/year**.

If, and only if, every kilogram of modelled hydrogen actually **displaced the same mass of unabated natural-gas-derived hydrogen**, gross reference emissions associated with the displaced fossil production would be:

- Low: `3,463.489 t H2/year × 10 t CO2e/t H2` = **34,635 t CO2e/year**.
- High: `3,463.489 t H2/year × 12 t CO2e/t H2` = **41,562 t CO2e/year**.

**Do not report this as a measured or net lifecycle emissions reduction.** A net result requires the actual emissions associated with renewable electricity generation, the electrolyser's materials and operation, water treatment, storage/transport, the actual fossil-hydrogen counterfactual, and verification of off-taker displacement. Even a fully renewable-only electricity allocation is not necessarily zero-lifecycle emissions. If the grid-purchase operating scenario is discussed, do not call all of its hydrogen green without evidence of source and certification.

A possible careful report sentence:
> Under the conditional assumption that the 3,463 tonnes/year of modelled renewable-powered hydrogen replaces the same quantity of unabated natural-gas hydrogen, IEA emissions intensities imply approximately 34.6–41.6 ktCO2e/year of *gross fossil-hydrogen production emissions displaced*. This is not a net project lifecycle saving, nor evidence of a contracted off-taker.

Do **not** additionally claim the curtailed MWh are 'avoided emissions' without a sourced marginal grid-emissions factor, dispatch counterfactual, and proof that exported electricity actually substitutes fossil generation.

## 4. References / official links

1. DESNZ/Arup (2025), *Renewable Energy Generation Cost and Technical Assumptions – Onshore Wind and Solar PV*, Table 46. https://assets.publishing.service.gov.uk/media/68ba91f411b4ded2da19fe92/onshore-wind-and-solar-pv-cost-electricity-report-update-2024.pdf
2. NREL (2015), *Best Practices Handbook for the Collection and Use of Solar Resource Data*, §6.4.1.1, performance ratio 0.8 ±0.1. https://www.nrel.gov/docs/fy15osti/63112.pdf
3. European Central Bank, EXR.A.GBP.EUR.SP00.A, annual EUR/GBP averages, 2025 value 0.85679. https://data.ecb.europa.eu/data/datasets/EXR
4. DESNZ (2023), HAR1 successful projects and weighted £241/MWh hydrogen strike price. https://www.gov.uk/government/publications/hydrogen-production-business-model-net-zero-hydrogen-fund-shortlisted-projects/hydrogen-production-business-model-net-zero-hydrogen-fund-har1-successful-projects
5. IEA (2024), *Global Hydrogen Review*, chapter on GHG emissions of hydrogen (unabated natural gas 10–12 kg CO2e/kg H2). https://www.iea.org/reports/global-hydrogen-review-2024/ghg-emissions-of-hydrogen-and-its-derivatives
6. NREL (2024), *Annual Technology Baseline: Utility-Scale Battery Storage* (15-year model with fixed O&M including augmentation). https://atb.nrel.gov/electricity/2024/utility-scale_battery_storage
7. NESO (2025/2026), electrolysis CAPEX, OPEX, and hydrogen levelised cost dataset (check units). https://www.neso.energy/data-portal/levelised-cost-green-hydrogen
8. ECMWF, *ERA5 data documentation* (`ssrd` surface solar radiation downwards, J/m²). https://confluence.ecmwf.int/spaces/CKB/pages/76414402/ERA5+data+documentation
9. University of Edinburgh, *MMCS 2026–2027 Project Brief* (team-supplied document; primary source for the 2-hour battery and 20%–100% PEM loading).

## 5. What to do with these files

1. Save `sustainability_displacement_summary.py` in the **main `Xpress_Tier2A` folder**.
2. Run it; it reads the existing 42-scenario file and writes `output/sustainability_displacement_scenarios.csv`.
3. Store this audit as a *draft evidence register* near the report files. Use it to populate the final assumptions table and references; **do not edit the validated optimisation**.
