"""MMCS Tier 2A: turn downloaded ERA5 SSRD NetCDF files into a daily solar profile.

Run: python solar_profile.py
Dependencies: numpy, pandas, xarray, netCDF4 (or h5netcdf).
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import xarray as xr

BASE = Path(__file__).resolve().parent
RAW_DIR = BASE / 'data_raw'
OUT_DIR = BASE / 'output'

# Representative land-side study location near Crimond, Aberdeenshire.
TARGET_LAT = 57.60
TARGET_LON = -1.92
REFERENCE_CAPACITY_MW = 60.1   # Scenario reference only, NOT a required investment.
PERFORMANCE_RATIO = 0.80       # Simplified assumption; test e.g. 0.70--0.90.
START_DATE = '2020-01-01'
END_DATE = '2026-09-18'         # Align to current team's study period.
EXPECTED_HOURS = 24


def open_one(path):
    
    """Read one NetCDF, select one nearby grid cell, return timestamp/SSRD rows."""
    
    ds = xr.open_dataset(path)
    try:
        if 'ssrd' in ds.data_vars:
            var = 'ssrd' # Surface solar radiation downwards (SSRD)
        else:
            matches = [v for v in ds.data_vars if v.lower() in (
                'surface_solar_radiation_downwards', 'surface_solar_radiation_downward')]
            if len(matches) != 1:
                raise ValueError(f'{path.name}: cannot identify SSRD variable: {list(ds.data_vars)}')
            var = matches[0]
        da = ds[var]
        lat_col = next((k for k in ('latitude', 'lat') if k in da.coords), None)
        lon_col = next((k for k in ('longitude', 'lon') if k in da.coords), None)
        time_col = next((k for k in ('valid_time', 'time') if k in da.coords), None)
        if time_col is None or lat_col is None or lon_col is None:
            raise ValueError(f'{path.name}: missing time/latitude/longitude coordinate')
        
        # ERA5 longitude may use -180..180 or 0..360.
        lon_values = np.asarray(da[lon_col].values)
        target_lon = TARGET_LON % 360 if np.nanmin(lon_values) >= 0 else TARGET_LON
        
        da = da.sel({lat_col: TARGET_LAT, lon_col: target_lon}, method='nearest')
        
        selected_lat = float(da[lat_col].values)
        selected_lon = float(da[lon_col].values)
        
        da = da.squeeze(drop=True)
        
        if da.ndim != 1 or da.dims[0] != time_col:
            raise ValueError(f'{path.name}: unexpected remaining dimensions {da.dims}')
        frame = pd.DataFrame({
            'valid_time_utc': pd.to_datetime(da[time_col].values, utc=True),
            'ssrd_j_per_m2': np.asarray(da.values, dtype=float),
        })
        return frame, selected_lat, selected_lon
    finally:
        ds.close()


def create_profile(raw_dir=RAW_DIR, out_dir=OUT_DIR):
    raw_dir, out_dir = Path(raw_dir), Path(out_dir)
    files = sorted(set(raw_dir.glob('*.nc')) | set(raw_dir.glob('*.nc4')))
    if not files:
        raise FileNotFoundError(
            f'No .nc files in {raw_dir}. Download ERA5 NetCDF4 files and place them there.')
    
    chunks = []
    coordinates = set()
    
    for path in files:
        print(f'Reading {path.name} ...')
        chunk, lat, lon = open_one(path)
        chunks.append(chunk)
        coordinates.add((round(lat, 6), round(lon, 6)))
    if len(coordinates) != 1:
        raise ValueError(f'Files selected different ERA5 grid cells: {coordinates}')
    grid_lat, grid_lon = next(iter(coordinates))
    
    df = pd.concat(chunks, ignore_index=True)
    df = df.sort_values('valid_time_utc').reset_index(drop=True)
    
    overlap = df.duplicated('valid_time_utc', keep=False)
    
    if overlap.any():
        divergent = df[overlap].groupby('valid_time_utc')['ssrd_j_per_m2'].agg(['min', 'max'])
        
        if ((divergent['max'] - divergent['min']).abs() > 0.1).any():
            raise ValueError('Overlapping source files disagree on SSRD values')
        df = df.drop_duplicates('valid_time_utc', keep='first')
    
    if not np.isfinite(df['ssrd_j_per_m2']).all():
        raise ValueError('Missing or infinite SSRD detected; inspect raw files')
   
    if (df['ssrd_j_per_m2'] < -100).any():
        raise ValueError('Substantially negative SSRD detected; inspect raw files/units')
    
    # ERA5 SSRD is an accumulated energy (J/m2) over the HOUR ENDING at valid_time.
    # UTC 00:00 represents the interval 23:00-00:00 on the preceding date.
    df['interval_start_utc'] = df['valid_time_utc'] - pd.Timedelta(hours=1)
    df['date'] = df['interval_start_utc'].dt.date
    df['irradiation_kwh_m2'] = df['ssrd_j_per_m2'].clip(lower=0) / 3_600_000 #1\ kWh=3,600,000 J
    start = pd.Timestamp(START_DATE).date()
    end = pd.Timestamp(END_DATE).date()
    df = df.loc[df['date'].between(start, end)].copy()
    daily = df.groupby('date', as_index=False).agg(
        irradiation_kwh_m2=('irradiation_kwh_m2', 'sum'),
        hours_observed=('irradiation_kwh_m2', 'size'),
    )
    expected = pd.date_range(START_DATE, END_DATE, freq='D')
    daily['date'] = pd.to_datetime(daily['date'])
    daily = pd.DataFrame({'date': expected}).merge(daily, on='date', how='left')
    incomplete = daily['hours_observed'].isna() | (daily['hours_observed'] != EXPECTED_HOURS)
    if incomplete.any():
        examples = daily.loc[incomplete, 'date'].dt.strftime('%Y-%m-%d').head(12).tolist()
        raise ValueError(f'{int(incomplete.sum())} missing/incomplete days (first: {examples}). '
                         'Check all yearly files were downloaded; ERA5 00:00 of the NEXT '
                         'day is needed to complete the previous UTC day.')
        
    # At 1 kW/m2 irradiance, 1 MWp produces 1 MW before performance losses.
    # For hourly accumulation, daily kWh/m2 equals ideal daily MWh per MWp.
    daily['solar_mwh_per_mwp'] = daily['irradiation_kwh_m2'] * PERFORMANCE_RATIO
    
    daily['reference_solar_energy_mwh'] = daily['solar_mwh_per_mwp'] * REFERENCE_CAPACITY_MW
    
    daily['reference_daily_mean_power_mw'] = daily['reference_solar_energy_mwh'] / 24
    daily['reference_capacity_factor'] = daily['solar_mwh_per_mwp'] / 24
    
    if not daily['reference_capacity_factor'].between(0, 1).all():
        raise ValueError('Solar daily capacity factor outside 0-1; check conversion')
    out_dir.mkdir(parents=True, exist_ok=True)
    profile_path = out_dir / 'tier2a_solar_daily_2020_2026.csv'
    daily['date'] = daily['date'].dt.strftime('%Y-%m-%d')
    daily.to_csv(profile_path, index=False, float_format='%.8f')
    
    meta = {
        'source': 'Copernicus ERA5 single levels: surface_solar_radiation_downwards',
        'variable': 'ssrd', 'units_raw': 'J/m2 per preceding hour',
        'selected_grid_latitude': grid_lat, 'selected_grid_longitude': grid_lon,
        'target_latitude': TARGET_LAT, 'target_longitude': TARGET_LON,
        'reference_solar_capacity_mwp': REFERENCE_CAPACITY_MW,
        'performance_ratio_assumed': PERFORMANCE_RATIO,
        'method': 'Approximate horizontal irradiance times PV peak capacity and performance ratio; '
                  'NOT tilted-plane irradiance or bankable yield estimate',
        'start': START_DATE, 'end': END_DATE,
        'source_files': [p.name for p in files],
        'dates': len(daily), 'note': 'Solar generation is simulated, not observed at an operating plant.'
    }
    meta_path = out_dir / 'tier2a_solar_metadata.json'
    meta_path.write_text(json.dumps(meta, indent=2), encoding='utf-8')
    print(f'Created {profile_path} ({len(daily)} daily observations)')
    print(f'ERA5 grid point: {grid_lat}, {grid_lon}; reference: {REFERENCE_CAPACITY_MW} MWp')
    print(f'Annual/partial-year reference output (MWh):')
    print(daily.assign(year=daily['date'].str[:4]).groupby('year')['reference_solar_energy_mwh'].sum().round(1))
    return daily


if __name__ == '__main__':
    create_profile()
