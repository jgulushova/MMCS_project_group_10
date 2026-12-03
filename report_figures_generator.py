"""Generate seven MMCS report figures from existing validated CSVs.

Place alongside tier2a_model.py in Xpress_Tier2A, then run this script.
No Xpress solve and no changes to model scripts or output CSVs.
Requires pandas, numpy, matplotlib.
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
FIG.mkdir(exist_ok=True, parents=True)

plt.rcParams.update({
    'figure.dpi': 125,
    'savefig.dpi': 240,
    'font.size': 10,
    'axes.titlesize': 12,
    'axes.labelsize': 10,
    'axes.spines.top': False,
    'axes.spines.right': False,
})


def read(relative):
    path = ROOT / relative
    if not path.is_file():
        raise FileNotFoundError(f'Missing {path}')
    return pd.read_csv(path)


def finish(fig, filename):
    fig.savefig(FIG / (filename + '.png'), bbox_inches='tight', facecolor='white')
    fig.savefig(FIG / (filename + '.svg'), bbox_inches='tight', facecolor='white')
    plt.close(fig)
    print('Saved:', filename + '.png and .svg')


def plot_wind_solar_monthly():
    d = read('cleaned_data/tier2_model_inputs_2020_2025.csv')
    assert len(d) == 2192
    d['date'] = pd.to_datetime(d['date'])
    # Compare typical daily output per unit of nameplate capacity;
    # otherwise the 1,125 MW wind farm dwarfs a hypothetical 98 MWp solar farm.
    wind_nameplate_mw = 1125.0  # illustrative nameplate from project context
    d['wind_mwh_per_mw_day'] = d['wind_available_mwh'] / wind_nameplate_mw
    d['solar_mwh_per_mwp_day'] = d['solar_mwh_per_mwp']
    monthly = d.groupby(d['date'].dt.month)[
        ['wind_mwh_per_mw_day', 'solar_mwh_per_mwp_day']
    ].mean()
    x = np.arange(1, 13)
    fig, ax = plt.subplots(figsize=(9.4, 4.7))
    ax.plot(x, monthly['wind_mwh_per_mw_day'], marker='o', lw=2.3,
            label='Existing wind (per MW)')
    ax.plot(x, monthly['solar_mwh_per_mwp_day'], marker='s', lw=2.3,
            label='New solar proxy (per MWp)')
    ax.set(xticks=x, xticklabels=['Jan','Feb','Mar','Apr','May','Jun',
                                  'Jul','Aug','Sep','Oct','Nov','Dec'],
           ylabel='Average daily output (MWh / MW installed / day)',
           title='Seasonal generation profiles | 2020–2025')
    ax.legend(frameon=False)
    ax.grid(axis='y', alpha=.22)
    fig.text(.125, .01,
             'Solar: ERA5 ssrd with PR=0.80; wind normalised by assumed 1,125 MW nameplate.\n'
             'These are weather-dependent availability profiles, not a solar site feasibility estimate.',
             fontsize=8, alpha=.75)
    fig.subplots_adjust(bottom=.23)
    finish(fig, '01_monthly_wind_vs_solar')


def get_cases():
    d = read('output/final_price_scenario_comparison.csv')
    assert len(d) == 42
    lecturer = d[(d.price_scenario=='lecturer_original') &
                 (d.dispatch=='demand_first') & (d.grid_scenario=='uncapped')].sort_values('solar_mwp')
    ofgem = d[(d.price_scenario=='ofgem_monthly_scaled') &
               (d.dispatch=='demand_first') & (d.grid_scenario=='uncapped')].sort_values('solar_mwp')
    market = d[(d.price_scenario=='ofgem_monthly_scaled') &
                (d.dispatch=='market') & (d.grid_scenario=='illustrative_1125_MW')].sort_values('solar_mwp')
    assert len(lecturer)==len(ofgem)==len(market)==7
    a=lecturer.loc[np.isclose(lecturer.solar_mwp,0),'annual_incremental_gbp'].iloc[0]
    b=ofgem.loc[np.isclose(ofgem.solar_mwp,98),'annual_incremental_gbp'].iloc[0]
    assert np.isclose(a, 15104796.67, atol=1)
    assert np.isclose(b, 16266349, atol=100)  # circa, 98 MWp reference
    return lecturer,ofgem,market


def plot_solar_marginal():
    lecturer,ofgem,_=get_cases()
    fig,(a,b)=plt.subplots(2,1,figsize=(10,7.4),sharex=True,
                            gridspec_kw={'height_ratios':[1.25,1]})
    for d,name in [(lecturer,'Lecturer daily prices'),(ofgem,'Ofgem monthly-scaled prices')]:
        x=d.solar_mwp.to_numpy(dtype=float)
        y=d.solar_net_gain_gbp.to_numpy(dtype=float)/1e6
        a.plot(x,y,'o-',lw=2.2,markersize=5,label=name)
        mids=(x[1:]+x[:-1])/2
        slope=np.diff(y)*1e3/np.diff(x) # £thousand/year per MWp
        b.plot(mids,slope,'s-',lw=1.8,markersize=5,label=name)
    for ax in (a,b):
        ax.axhline(0,color='gray',lw=.9)
        ax.axvline(50,linestyle=':',color='gray',alpha=.7)
        ax.axvline(98,linestyle='--',color='gray',alpha=.7)
        ax.grid(axis='y',alpha=.2)
    a.set(title='Solar investment value and finite-difference marginal value | demand-first',
          ylabel='Additional annual net value (£m/year)')
    a.legend(frameon=False,loc='best')
    b.set(xlabel='Solar capacity (MWp)',
          ylabel='Adjacent-interval marginal net value\n(£000/year per MWp)')
    b.legend(frameon=False,loc='best')
    b.text(50, b.get_ylim()[1]*.85, '50 MWp',ha='left',fontsize=8)
    b.text(98, b.get_ylim()[1]*.7, '98 MWp',ha='left',fontsize=8)
    fig.text(.13,.015,'Marginal values are finite differences between tested sizes, not derivatives or a proven global optimum.',
             fontsize=8,alpha=.75)
    fig.subplots_adjust(hspace=.24,bottom=.11)
    finish(fig,'02_solar_marginal_value')


def plot_offtake():
    d=read('output/hydrogen_offtake_sensitivity.csv')
    d=d.sort_values('offtake_limit_tonnes')
    # The final row is an assumed no-commercial-offtake-cap scenario, not
    # a genuine 34,392 tonne buyer commitment. Use categorical positions.
    labels=['1,000','2,500','5,000','10,000','No cap']
    assert len(d)==5 and 'No commercial cap' in d['scenario'].iloc[-1]
    x=np.arange(len(d))
    h=d.electrolyser_mw.to_numpy()
    val=d.annual_incremental_gbp.to_numpy()/1e6
    fig,(a,b)=plt.subplots(1,2,figsize=(10.2,4.3),sharex=True)
    a.plot(x,h,'o-',lw=2.2)
    b.plot(x,val,'s-',lw=2.2)
    for ax in (a,b):
        ax.grid(axis='y',alpha=.22)
        ax.set_xticks(x,labels)
        ax.tick_params(axis='x',labelrotation=20)
        ax.set_xlabel('Maximum hydrogen sales (tonnes/year)')
    a.set(ylabel='Optimised electrolyser (MW)',title='Electrolyser sizing')
    b.set(ylabel='Annual net contribution (£m/year)',title='Financial contribution')
    fig.suptitle('Hydrogen offtake constraint | lecturer-price demand-first',fontsize=13,y=1.04)
    fig.text(.1,-.05,'“No cap” is a hypothetical upper bound, not evidence of a buyer contract.',fontsize=8,alpha=.75)
    finish(fig,'03_offtake_and_electrolyser')


def plot_hydrogen_annual():
    d=read('output/hydrogen_annual_net_profitability.csv')
    p=d.pivot(index='year',columns='scenario',values='annual_net_gbp')/1e6
    assert len(p)==6
    years=p.index.astype(str).to_list()
    x=np.arange(len(years));w=.35
    fig,ax=plt.subplots(figsize=(9.4,4.7))
    ax.bar(x-w/2,p['fixed_9_50'],w,label='Fixed £9.50/kg')
    ax.bar(x+w/2,p['market_linked'],w,label='Illustrative market-linked H₂ price')
    ax.axhline(0,color='gray',lw=1)
    ax.set(xticks=x,xticklabels=years,ylabel='Modelled annual net contribution (£m/year)',
           title='Hydrogen profitability by historical year | fixed vs price-linked')
    ax.grid(axis='y',alpha=.2)
    ax.legend(frameon=False)
    fig.text(.12,.015,'Each scenario retains its own optimised six-year electrolyser size; prices are illustrative, not observed H₂ sales.',
             fontsize=8,alpha=.8)
    fig.subplots_adjust(bottom=.17)
    finish(fig,'04_hydrogen_annual_profitability')


def plot_robustness():
    d=read('output/hydrogen_year_robustness_normalised.csv')
    piv=d.pivot(index='year_scenario',columns='hydrogen_price_scenario',values='annual_incremental_gbp')/1e6
    order=['all_years','without_2022','without_2020']
    x=np.arange(3);w=.25
    fig,ax=plt.subplots(figsize=(9.4,4.8))
    names=[('fixed_9_50','Fixed £9.50/kg'),
           ('market_linked_original','Linked, original mean'),
           ('market_linked_renormalised','Linked, re-normalised to £9.50/kg')]
    for i,(col,label) in enumerate(names):
        ax.bar(x+(i-1)*w,[piv.loc[s,col] for s in order],w,label=label)
    ax.set(xticks=x,xticklabels=['All years','Exclude 2022','Exclude 2020'],
           ylabel='Optimised annual net contribution (£m/year)',
           title='Year-exclusion robustness | hydrogen investment')
    ax.grid(axis='y',alpha=.2)
    ax.legend(frameon=False,fontsize=8)
    fig.text(.12,.015,'The year exclusions also alter wind and demand conditions; mean-price normalisation is not a pure timing test.',
             fontsize=8,alpha=.8)
    fig.subplots_adjust(bottom=.18)
    finish(fig,'05_hydrogen_year_robustness')


def plot_solar_integration():
    lecturer,ofgem,_=get_cases()
    x=np.arange(2);w=.35
    fig,ax=plt.subplots(figsize=(8.9,4.8))
    data=[]
    for d in (lecturer,ofgem):
        no=d.loc[np.isclose(d.solar_mwp,0),'annual_incremental_gbp'].iloc[0]/1e6
        with_solar=d.loc[np.isclose(d.solar_mwp,98),'annual_incremental_gbp'].iloc[0]/1e6
        data.append((no,with_solar))
    ax.bar(x-w/2,[e[0] for e in data],w,label='Hydrogen only (0 MWp solar)')
    ax.bar(x+w/2,[e[1] for e in data],w,label='Joint investment (98 MWp solar)')
    for i,(h,s) in enumerate(data):
        ax.text(i, max(h,s)+.32,f'Solar effect: {s-h:+.2f}m',ha='center',fontsize=9)
    ax.set(xticks=x,xticklabels=['Lecturer original','Ofgem monthly-scaled'],
           ylabel='Annual incremental net contribution (£m/year)',
           title='Does 98 MWp solar improve the optimised hydrogen investment?')
    ax.set_ylim(0,21)
    ax.legend(frameon=False)
    ax.grid(axis='y',alpha=.2)
    fig.text(.11,.016,'This compares integration value; it does not establish a reduction in financial risk (a “hedge”).',
             fontsize=8,alpha=.8)
    fig.subplots_adjust(bottom=.17)
    finish(fig,'06_hydrogen_solar_integration')


def plot_payback_capex():
    lecturer,ofgem,market=get_cases()
    fig,(a,b)=plt.subplots(1,2,figsize=(10.5,4.5))
    for d,label in [(ofgem,'Demand-first'),(market,'Market (1,125 MW cap)')]:
        x=d.solar_mwp.to_numpy()
        a.plot(x,d.total_capex_gbp.to_numpy()/1e6,'o-',lw=2,label=label)
        b.plot(x,d.indicative_simple_payback_years,'s-',lw=2,label=label)
    a.set(ylabel='Total new investment CAPEX (£m)',xlabel='Solar capacity (MWp)',
          title='Capital required')
    b.set(ylabel='Indicative simple payback (years)',xlabel='Solar capacity (MWp)',
          title='Indicative payback')
    for ax in (a,b): ax.grid(axis='y',alpha=.2);ax.legend(frameon=False,fontsize=8)
    fig.suptitle('Investment scale and payback | Ofgem-scaled prices',fontsize=13,y=1.04)
    fig.text(.1,-.06,'Payback is based on modelled annual operating contribution before annualised capital recovery; not discounted cash flow.',
             fontsize=8,alpha=.8)
    finish(fig,'07_investment_capex_and_payback')


def plot_dispatch_comparison():
    lecturer,ofgem,market=get_cases()
    fig,(a,b)=plt.subplots(1,2,figsize=(10.5,4.4))
    for d,label in [(ofgem,'Demand-first'),(market,'Market, capped')]:
        x=d.solar_mwp.to_numpy()
        a.plot(x,d.electrolyser_mw,'o-',lw=2,label=label)
        b.plot(x,d.curtailment_percent,'s-',lw=2,label=label)
    a.set(xlabel='Solar capacity (MWp)',ylabel='Optimised electrolyser (MW)',title='Hydrogen capacity')
    b.set(xlabel='Solar capacity (MWp)',ylabel='Renewable curtailment (%)',title='Curtailment')
    for ax in (a,b): ax.grid(axis='y',alpha=.2);ax.legend(frameon=False,fontsize=8)
    fig.suptitle('Operating frameworks are not interchangeable | Ofgem-scaled prices',fontsize=13,y=1.05)
    fig.text(.1,-.06,'The market dispatch model can export electricity; market exports must not be labelled as residual demand served.',
             fontsize=8,alpha=.8)
    finish(fig,'08_dispatch_comparison')


if __name__ == '__main__':
    plot_wind_solar_monthly()
    plot_solar_marginal()
    plot_offtake()
    plot_hydrogen_annual()
    plot_robustness()
    plot_solar_integration()
    plot_payback_capex()
    plot_dispatch_comparison()
    print('\nREPORT FIGURES GENERATED: 8 FIGURES (PNG AND SVG)')
