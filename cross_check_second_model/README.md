# Second model (independent cross-check)

The `Battery/`, `Hydrogen/` and `Mixed/` notebooks are the team's separately developed cross-check models, retained as supplied. They are not the input models used to produce the main report tables or primary Xpress results.

Their assumptions differ materially: the notebooks use 20 MW discrete electrolyser units, a separate `master_energy_dataset.csv`, a differently defined energy balance, electrolyser CAPEX £1.83m/MW, and in the mixed notebook £4/kg hydrogen. Other cost, lifetime, and storage assumptions also differ. Do not compare objective values or capacities without aligning the objective, annualisation, data period, demand-service rule, offtake, and costs.

Notebook outputs may depend on execution order. Saved notebook outputs were not independently rerun in this package. To verify, use a Python environment with FICO Xpress and Jupyter, open each notebook in its own directory, restart the kernel and run all cells top to bottom. The `.lp` exports were omitted as generated solver intermediates.

## How it compares with the main model

When the same 5,000 t contract and annualised costs are applied, this model chooses 40 MW of electrolysis (two 20 MW units) against 39 MW in the main market-dispatch model. Its no-investment baseline (£114.8m a year) is within 0.7% of the main model's (£115.6m), and it also selects no battery at the brief's cost. These checks were reproduced by rebuilding the notebook formulation in SciPy/HiGHS.

## Before submission

Restart the kernel and run all cells top to bottom in each notebook. The saved outputs are out of order: the Mixed notebook's last cell has execution count 35, and the Battery notebook's last two cells have not been run. The Hydrogen and Mixed notebooks now link production to the on/off variable, so the 20% minimum-load rule is active; rerunning them may change the saved electrolyser results.
