"""

M5: Hydrogen electricity use as a fraction of modelled annual generation.

Run from the Xpress_Tier2A project directory. No Xpress solver required.
Uses the existing, validated scenario-comparison CSV.

"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'output' / 'final_price_scenario_comparison.csv'
DEST = ROOT / 'output' / 'hydrogen_generation_share_m5.csv'

if not SOURCE.is_file():
    raise FileNotFoundError(f'Missing {SOURCE}. Run final_price_scenario_tables.py first.')

source = pd.read_csv(SOURCE)
required = ['price_scenario','dispatch','grid_scenario','tier','solar_mwp',
            'annual_generation_mwh','annual_hydrogen_input_mwh',
            'hydrogen_produced_tonnes_per_year','electrolyser_mw']
missing = [col for col in required if col not in source.columns]
if missing:
    raise ValueError(f'Missing CSV columns: {missing}')

# Tier 1 uses no new solar. Prefer one uncapped grid scenario to avoid duplicate
# entries for the illustrative market grid constraint.
base = source.loc[(source['solar_mwp'].abs() < 1e-8) &
                  (source['grid_scenario'] == 'uncapped')].copy()
if len(base) != 4:
    raise ValueError(f'Expected 4 Tier 1 comparisons (2 price cases x 2 dispatch rules); got {len(base)}')
if (base['annual_generation_mwh'] <= 0).any():
    raise ValueError('Annual generation must be strictly positive.')

base['hydrogen_share_of_generation_percent'] = (
    100 * base['annual_hydrogen_input_mwh'] / base['annual_generation_mwh']
)
result = base[['price_scenario','dispatch','tier','solar_mwp','electrolyser_mw',
               'annual_generation_mwh','annual_hydrogen_input_mwh',
               'hydrogen_produced_tonnes_per_year',
               'hydrogen_share_of_generation_percent']].sort_values(
    ['price_scenario','dispatch'])

reference = result.loc[(result['price_scenario']=='lecturer_original') &
                       (result['dispatch']=='demand_first')]
if len(reference) != 1:
    raise ValueError('Lecturer demand-first base case missing or ambiguous.')
ref_share = float(reference.iloc[0]['hydrogen_share_of_generation_percent'])
if not 5.0 <= ref_share <= 5.5:
    raise ValueError(f'Unexpected reference hydrogen share: {ref_share:.3f}%')

DEST.parent.mkdir(parents=True, exist_ok=True)
result.to_csv(DEST,index=False)
print('===== M5 HYDROGEN SHARE OF GENERATION =====')
print('Tier 1 (zero solar); unconstrained-grid cases only; 2020–2025 annual averages')
for _, r in result.iterrows():
    print(f"{r['price_scenario']:22s} | {r['dispatch']:12s} | "
          f"H2 electricity {r['annual_hydrogen_input_mwh']:,.0f} MWh/y | "
          f"generation {r['annual_generation_mwh']:,.0f} MWh/y | "
          f"share {r['hydrogen_share_of_generation_percent']:.2f}%")
print(f'Base case check: PASSED ({ref_share:.2f}%)')
print(f'Saved: {DEST}')
print('M5 COMPLETE')
print('NOTE: The denominator is the modelled wind generation, not national generation.')
print('NOTE: A claim that 5% is typical for wind–hydrogen projects requires an external source.')
