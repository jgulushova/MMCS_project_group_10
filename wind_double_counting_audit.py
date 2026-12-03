"""Audit national generation and client wind inclusion; does NOT assert inclusion."""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
IN = ROOT / 'data_inputs'
OUT = ROOT / 'output'
OUT.mkdir(exist_ok=True)

clean = pd.read_csv(ROOT / 'cleaned_data/tier2_model_inputs_2020_2025.csv', parse_dates=['date'])
demand = pd.read_csv(IN / 'daily_demand.csv')
demand['date'] = pd.to_datetime(demand['startTime'], utc=True).dt.tz_convert(None).dt.normalize()
total = pd.read_csv(IN / 'daily_generation_total.csv', parse_dates=['date'])
wind = pd.read_csv(IN / 'wind_farm_generation.csv', parse_dates=['date'])
fuel = pd.read_csv(IN / 'daily_generation_by_fuel.csv')
fuel['date'] = pd.to_datetime(fuel['date'])

fuel_sums = fuel.groupby('date', as_index=False)['MW'].sum()
matched = total.merge(fuel_sums, on='date', validate='one_to_one')
assert np.allclose(matched['total_MW'], matched['MW'], atol=1e-9)

wind_national = fuel.loc[fuel['psrType'].isin(['Wind Onshore', 'Wind Offshore'])]
wind_national = wind_national.groupby('date', as_index=False)['MW'].sum()
wind_compare = wind.merge(wind_national, on='date', validate='one_to_one')
print('NATIONAL TOTAL MATCHES SUM OF ALL FUEL TYPES: PASSED')
print('Client vs national wind correlation:', round(wind_compare.wind_farm_MW.corr(wind_compare.MW), 3))
print('Client exceeds national wind on days:', int((wind_compare.wind_farm_MW > wind_compare.MW).sum()))

obs = clean.merge(demand[['date', 'demand']], on='date', how='left', validate='one_to_one')
obs = obs.merge(total, on='date', how='left', validate='one_to_one')
obs = obs.merge(wind, on='date', how='left', validate='one_to_one')
obs = obs.loc[~obs.demand_imputed & ~obs.total_MW_imputed]
obs = obs.dropna(subset=['demand', 'total_MW', 'wind_farm_MW']).copy()

base = np.maximum(obs['demand'] - obs['total_MW'], 0.0) * 24
assert np.allclose(base, obs['residual_demand_mwh'], atol=1e-9)
embedded = np.maximum(obs['demand'] - obs['total_MW'] + obs['wind_farm_MW'], 0.0) * 24
wind_mwh = obs['wind_available_mwh'].to_numpy()
base_mwh = base.to_numpy()
alt_mwh = embedded.to_numpy()

obs['residual_if_wind_in_national_mwh'] = alt_mwh
obs['base_served_mwh'] = np.minimum(wind_mwh, base_mwh)
obs['embedded_served_mwh'] = np.minimum(wind_mwh, alt_mwh)
obs['base_surplus_mwh'] = np.maximum(wind_mwh - base_mwh, 0)
obs['embedded_surplus_mwh'] = np.maximum(wind_mwh - alt_mwh, 0)

print('Fully observed dates:', len(obs))
for label, col in [
    ('Current residual', 'residual_demand_mwh'),
    ('Residual if wind embedded', 'residual_if_wind_in_national_mwh'),
    ('Wind served: current', 'base_served_mwh'),
    ('Wind served: embedded', 'embedded_served_mwh'),
    ('Wind surplus: current', 'base_surplus_mwh'),
    ('Wind surplus: embedded', 'embedded_surplus_mwh'),
]:
    print(f'{label}: {obs[col].mean():,.2f} MWh/observed day')

obs[['date', 'demand', 'total_MW', 'wind_farm_MW',
     'residual_demand_mwh', 'residual_if_wind_in_national_mwh',
     'base_served_mwh', 'embedded_served_mwh',
     'base_surplus_mwh', 'embedded_surplus_mwh']].to_csv(
        OUT / 'wind_double_counting_audit_observed_days.csv', index=False)
print('WIND INCLUSION STATUS: UNRESOLVED FROM SUPPLIED DATA')
print('WIND DOUBLE-COUNTING AUDIT: COMPLETED')