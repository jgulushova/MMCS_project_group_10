"""M4: hydrogen-equivalent electricity price versus both existing price cases.

Run from Xpress_Tier2A. Reads only validated project inputs and writes new
M4 CSVs and figures. No Xpress solve or changes to optimisation files.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'output'
FIG = OUT / 'report_figures'
FIG.mkdir(parents=True, exist_ok=True)

# Mirrors tier2a_model.ModelConfig and its variable-cost coefficient.
# Deliberately avoids importing xpress, since this calculation needs no optimiser.
HYDROGEN_PRICE_PER_KG = 9.50
HYDROGEN_KWH_PER_KG = 55.9

PRICE_COL = 'avg_price_£_per_MWh'

variable_opex_per_kg = 0.003114423 * 39.4  # same as tier2a_model.py
h2_gross = HYDROGEN_PRICE_PER_KG * 1000 / HYDROGEN_KWH_PER_KG
h2_net = (HYDROGEN_PRICE_PER_KG - variable_opex_per_kg) * 1000 / HYDROGEN_KWH_PER_KG

base = pd.read_csv(ROOT / "cleaned_data" / "tier2_model_inputs_2020_2025.csv", parse_dates=["date"]).sort_values("date")
base['month'] = base['date'].dt.to_period('M')
monthly_path = OUT / 'electricity_monthly_comparison.csv'
if not monthly_path.exists():
    raise FileNotFoundError('Missing output/electricity_monthly_comparison.csv. Run compare_electricity_prices.py first.')
monthly = pd.read_csv(monthly_path, parse_dates=['month'])
monthly['month'] = monthly['month'].dt.to_period('M')
if len(monthly) != 72 or monthly['month'].duplicated().any():
    raise ValueError('Expected 72 unique months in electricity_monthly_comparison.csv.')
if (monthly['lecturer_price'] <= 0).any():
    raise ValueError('Monthly lecturer averages must be positive.')
monthly['scale_factor'] = monthly['ofgem_price'] / monthly['lecturer_price']
factors = base['month'].map(monthly.set_index('month')['scale_factor'])
if factors.isna().any() or not np.isfinite(factors).all():
    raise ValueError('Ofgem factor mapping incomplete/non-finite.')
base['lecturer_price_gbp_mwh'] = base[PRICE_COL].astype(float)
base['ofgem_scaled_price_gbp_mwh'] = base['lecturer_price_gbp_mwh'] * factors.to_numpy()
check = base.groupby('month')['ofgem_scaled_price_gbp_mwh'].mean()
target = monthly.set_index('month')['ofgem_price'].reindex(check.index)
assert np.allclose(check.to_numpy(), target.to_numpy(), rtol=0, atol=1e-5), '72-month Ofgem reproduction failed.'

cases = [('lecturer_original', 'lecturer_price_gbp_mwh', 'Lecturer daily market-index prices', '#346EA7'),
         ('ofgem_monthly_scaled', 'ofgem_scaled_price_gbp_mwh', 'Ofgem monthly-scaled lecturer daily prices', '#D18C3C')]
records = []
for case, field, _, _ in cases:
    values = base[field].to_numpy()
    above = values > h2_net
    equal = np.isclose(values, h2_net, atol=1e-9, rtol=0)
    for year in [*sorted(base['date'].dt.year.unique()), 'all_years']:
        mask = np.ones(len(base), dtype=bool) if year == 'all_years' else base['date'].dt.year.to_numpy() == year
        records.append({'price_case':case, 'year':year, 'observed_days':int(mask.sum()),
                        'days_above_net_h2_equivalent':int((above & mask).sum()),
                        'days_equal_net_h2_equivalent':int((equal & mask).sum()),
                        'fraction_above_pct':100 * float((above & mask).sum())/int(mask.sum()),
                        'mean_daily_price_gbp_mwh':float(values[mask].mean()),
                        'gross_h2_equivalent_gbp_mwh':h2_gross,
                        'net_h2_equivalent_gbp_mwh':h2_net})
summary = pd.DataFrame(records)
summary_path = OUT / 'hydrogen_equivalent_price_m4_summary.csv'
summary.to_csv(summary_path, index=False)
daily_path = OUT / 'hydrogen_equivalent_price_m4_daily.csv'
base[['date', 'lecturer_price_gbp_mwh', 'ofgem_scaled_price_gbp_mwh']].assign(
    net_hydrogen_equivalent_gbp_mwh=h2_net,
    gross_hydrogen_equivalent_gbp_mwh=h2_gross
).to_csv(daily_path,index=False)

fig, axs = plt.subplots(2,1,figsize=(13,8),sharex=True,layout='constrained')
for ax, (case, field, label, colour) in zip(axs, cases):
    ax.plot(base['date'],base[field],linewidth=.5,alpha=.25,color=colour,label='Daily price')
    month_avg = base.groupby('month')[field].mean()
    ax.plot(month_avg.index.to_timestamp(),month_avg.values,linewidth=1.8,color=colour,label='Monthly mean')
    ax.axhline(h2_net,color='#202020',linestyle='--',linewidth=1.7,label=f'Net hydrogen equivalent: £{h2_net:.1f}/MWh')
    n = int(summary.loc[(summary['price_case']==case)&(summary['year']=='all_years'),'days_above_net_h2_equivalent'].iloc[0])
    ax.set_title(f'{label} | {n} / {len(base)} days above threshold',loc='left',fontsize=11)
    ax.set_ylabel('Electricity price (£/MWh)')
    ax.grid(alpha=.2)
    ax.legend(fontsize=9,loc='upper right')
axs[-1].set_xlabel('Date')
fig.suptitle('M4 | Electricity market prices versus hydrogen conversion value',fontsize=14)
fig.text(.5,-.01,'The £/MWh threshold is a marginal operating comparison, not a guarantee of economic dispatch.\n'
                 'Ofgem scenario rescales lecturer daily prices to match monthly Ofgem means; not observed Ofgem daily prices.',
         ha='center',va='top',fontsize=9)
for ext in ['png','svg']:
    fig.savefig(FIG / f'11_hydrogen_equivalent_electricity_price.{ext}',dpi=180,bbox_inches='tight')
plt.close(fig)

print('===== M4 HYDROGEN-EQUIVALENT ELECTRICITY PRICE =====')
print(f'Hydrogen price: £{HYDROGEN_PRICE_PER_KG:.2f}/kg | energy: {HYDROGEN_KWH_PER_KG:.1f} kWh/kg')
print(f'Gross equivalent: £{h2_gross:.2f}/MWh')
print(f'Net of £{variable_opex_per_kg:.4f}/kg variable OPEX: £{h2_net:.2f}/MWh')
print('Monthly Ofgem scaling: 72 / 72 months MATCHED')
for case,_,_,_ in cases:
    s = summary[(summary.price_case==case)&(summary.year=='all_years')].iloc[0]
    print(f'{case}: {int(s.days_above_net_h2_equivalent)}/{int(s.observed_days)} days above net threshold ({s.fraction_above_pct:.2f}%)')
print('Year-by-year crossing counts:')
print(summary[summary.year!='all_years'].pivot(index='year',columns='price_case',values='days_above_net_h2_equivalent').to_string())
print('Saved:', summary_path)
print('Saved:', daily_path)
print('Saved:', FIG / '11_hydrogen_equivalent_electricity_price.png')
print('Saved:', FIG / '11_hydrogen_equivalent_electricity_price.svg')
print('M4 COMPLETE')
