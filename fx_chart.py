"""Render the toolkit's holding-period scenario report."""
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm, LinearSegmentedColormap


def chart_fx(r, output):
    spot = r["fx"]["spot"]
    fee = r["fee"]
    rates = r["fx"]["chart_rates"]
    days = (30, 60, 90, 180)
    data = []
    priorities = {"BID": 0, "PASS": 1, "HIST.": 2}
    for row in r["t4"]:
        screen = row["holding_screen"]
        if not screen["scenario_pnl"]:
            continue
        tag = {"bid ceiling":"BID", "observed ask":"PASS", "historical fill":"HIST."}[screen["entry_basis"]]
        data.append((row["token"], row["value"], screen["entry"], row["test_listing"],
                     screen["downside_nominal_break_even_days"], screen["scenario_pnl"], tag))
    if not data:
        return
    data.sort(key=lambda row: (priorities[row[-1]], row[4]))
    group_boundaries = [i-.5 for i in range(1, len(data)) if data[i][-1] != data[i-1][-1]]
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10})
    fig=plt.figure(figsize=(17,8.2),facecolor='white')
    gs=fig.add_gridspec(1,5,width_ratios=[2.30,3.05,3.05,3.05,1.26],left=.037,right=.982,top=.74,bottom=.16,wspace=.099)
    labels, *plots, flip=[fig.add_subplot(gs[0,i]) for i in range(5)]
    fig.text(.037,.932,'BAYC · USD profit by holding period',fontsize=26,weight='bold',color='#18283c')
    fig.text(.037,.875,f'ETH starts at ${spot:,.0f}  •  Fixed NFT exit prices  •  {fee:.1%} exit fees  •  {r["as_of"]} snapshot',fontsize=13,color='#41556b')
    fig.text(.037,.820,'Bid candidates ranked by when their USD profit turns negative in the downside scenario',fontsize=12,weight='bold',color='#18283c')

    for ax in [labels,*plots,flip]:
        ax.set_ylim(len(data)-.5,-.5)
        ax.set_yticks([])
        ax.tick_params(length=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
        for line in group_boundaries:
            ax.axhline(line,lw=2.6,color='white',zorder=5)
    labels.set_xlim(0,1)
    labels.set_xticks([])
    labels.set_title('Ape  /  entry → exit (ETH)',loc='left',fontsize=11,pad=13,weight='bold')
    flip.set_xlim(0,1)
    flip.set_xticks([])
    flip.set_title('Loss starts\nDownside',fontsize=10,pad=9,weight='bold')
    for i,(token,trait,entry,exit_price,loss_day,pnl,tag) in enumerate(data):
        shade='#ebf2f7' if tag=='BID' else '#f3f5f7'
        labels.axhspan(i-.46,i+.46,color=shade)
        flip.axhspan(i-.46,i+.46,color=shade)
        labels.text(.035,i-.11,f'#{token} {trait}',va='center',color='#18283c',weight='bold',fontsize=10)
        labels.text(.035,i+.22,f'{tag}  ·  {entry:.3f}'.rstrip('0')+f' → {exit_price:.2f}',va='center',color='#41556b',fontsize=8.5)
        flip.text(.5,i,'At entry' if loss_day==0 else f'{loss_day:.1f} days',ha='center',va='center',
                  color='#9d4028' if loss_day<=15 else '#18283c',weight='bold')

    cmap=LinearSegmentedColormap.from_list('pnl',['#96391f','#f7f6f3','#1b735b'])
    norm=TwoSlopeNorm(vmin=-5500,vcenter=0,vmax=9000)
    for j,(ax,rate,title) in enumerate(zip(plots,rates,[f'Downside · {rates[0]:+.0%} / 30d','Flat ETH',f'Upside · {rates[2]:+.0%} / 30d'])):
        values=[x[5][j] for x in data]
        ax.imshow(values,aspect='auto',cmap=cmap,norm=norm,zorder=1)
        ax.set_title(title,fontsize=12,pad=26,weight='bold')
        ax.set_xticks(range(4),[f'{d}d\n${spot*(1+rate)**(d/30):,.0f}' for d in days])
        ax.tick_params(axis='x',labeltop=True,top=False,labelbottom=False,pad=2)
        for k in range(1,4):
            ax.axvline(k-.5,color='white',lw=1.1)
        for i,series in enumerate(values):
            for k,val in enumerate(series):
                val=round(val)
                sign='−' if val<0 else '+' if val>0 else ''
                ink='white' if val < -3800 or val > 6400 else '#18283c'
                ax.text(k,i,f'{sign}${abs(val):,}',ha='center',va='center',fontsize=9,weight='bold',color=ink)

    fig.text(.037,.091,f'Cells show nominal USD P&L with {r["gas_eth"]:.3f} ETH upfront gas. Column headers show modeled ETH/USD. Taxes and foregone interest are excluded.',fontsize=10,color='#41556b')
    fig.text(.037,.060,'BID uses the previous bid ceiling. PASS uses the observed asking price. HIST. uses the Dec. 3 batch fill as a hypothetical entry.',fontsize=10,color='#41556b')
    fig.text(.037,.029,f'Loss starts is the break-even crossing under a smooth {abs(rates[0]):.0%} ETH decline per 30 days, assuming sale at the indicated test price.',fontsize=10,color='#41556b')
    fig.savefig(output,dpi=160)
    plt.close(fig)
