# Data preparation

These scripts built `cleaned_data/tier2_model_inputs_2020_2025.csv`, the single input file used by every model. They are included so that the data pipeline can be inspected. The models themselves only need the cleaned file.

| Order | Script | What it does |
| --- | --- | --- |
| 1 | `solar_profile.py` | Converts ERA5 surface solar radiation (J/m²) at Crimond into daily MWh per MWp (performance ratio 0.8) |
| 2 | `energy_system_clean_v2.py` | Cleans the aligned lecturer data: checks for suspicious zero-generation days and fills gaps |
| 3 | `tier2_model_inputs.py` | Builds residual demand, attaches prices and the solar profile, and writes the model input file |

**Note on paths:** these scripts were written in an earlier project folder. They expect their inputs in `data_raw/`, `data_inputs/` and `output/` next to the script, and step 2 starts from an aligned file (`energy_system_aligned_2020_2025.csv`) produced in that earlier folder. To rerun them, copy the scripts and the relevant input files into one working folder with that layout. The cleaned file in `cleaned_data/` is the verified input for all reported results.
