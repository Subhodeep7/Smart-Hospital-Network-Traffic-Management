#!/usr/bin/env python3
"""Create a comparison report from explicit, completed real-network trial IDs."""
import argparse
import json
from pathlib import Path
import statistics
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
MODES=['NONE','STATIC','ADAPTIVE']
COLORS={'NONE':'#d97a36','STATIC':'#287cc0','ADAPTIVE':'#169b81'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('ids',nargs='+',type=int)
    a=p.parse_args()
    trials=[]
    for exp in a.ids:
        folder=ROOT/'results'/f'experiment_{exp}'
        summary=json.loads((folder/'summary.json').read_text())
        if not summary['completed']:raise ValueError(f'Trial {exp} is partial; exclude it')
        summary['records']=json.loads((folder/'metrics.json').read_text())
        summary['events']=json.loads((folder/'events.json').read_text())
        summary['devices']=json.loads((folder/'iot_devices.json').read_text())
        trials.append(summary)
    groups={mode:[t for t in trials if t['mode']==mode] for mode in MODES}
    if any(not rows for rows in groups.values()):raise ValueError('Include every mode')
    signatures=[sorted((t['seed'],t['duration']) for t in groups[m]) for m in MODES]
    if signatures[1:]!=[signatures[0],signatures[0]]:raise ValueError('Modes must have matched seeds and durations')
    aggregates={}
    for mode,rows in groups.items():
        values=[r['overload']['medianWindowP95Ms'] for r in rows]
        aggregates[mode]={'trials':[r['experimentId'] for r in rows],
            'medianOverloadWindowP95Ms':statistics.median(values),
            'minTrialOverloadMedianMs':min(values),'maxTrialOverloadMedianMs':max(values),
            'medianWholeTrialWindowP95Ms':statistics.median(r['medianWindowP95Ms'] for r in rows),
            'meanWindowGapLossPercent':statistics.mean(r['meanLossRate'] for r in rows)*100,
            'meanUtilizationPercent':statistics.mean(r['meanUtilization'] for r in rows)*100}
    (ROOT/'results/comparison.json').write_text(json.dumps(aggregates,indent=2))
    seed=min(t['seed'] for t in trials)
    selected=[next(t for t in groups[m] if t['seed']==seed) for m in MODES]
    plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(2,1,figsize=(12,8),sharex=True,layout='constrained')
    for t in selected:
        records=t['records'];x=range(len(records));mode=t['mode']
        axes[0].plot(x,[r['icuDelayP95Ms'] for r in records],label=f"{mode} (trial {t['experimentId']})",color=COLORS[mode],linewidth=2)
        axes[1].plot(x,[r['bottleneckUtilization']*100 for r in records],color=COLORS[mode],linewidth=1.8)
    duration=selected[0]['duration']
    for ax in axes:
        ax.axvspan(duration*.2,duration*.65,color='#d97a36',alpha=.08,label='Overload phase')
        ax.grid(alpha=.18)
    axes[0].set_ylabel('ICU one-second p95 delay (ms)');axes[0].legend(loc='upper right')
    axes[1].set_ylabel('Bottleneck utilization (%)');axes[1].set_xlabel('Seconds since measurement start (approximately)')
    axes[0].set_title(f'Real Mininet traffic: 10 Mbps shared link | matched seed {seed}',loc='left',fontweight='bold')
    fig.savefig(ROOT/'results/comparison.png',dpi=160)
    plt.close(fig)
    lines=['# Measured network comparison','',
        'Generated from completed real Mininet trials on this computer. Mode order was shuffled; seeds, duration, traffic targets and topology were matched. This is a small same-topology experiment, not a statistical claim of universal superiority.','',
        '| Mode | Trial IDs | Median overload window-p95 (ms) | Range across trial medians (ms) | Mean gap loss (%) | Mean load (%) |',
        '|---|---|---:|---:|---:|---:|']
    for m,r in aggregates.items():
        lines.append(f"| {m} | {', '.join(map(str,r['trials']))} | {r['medianOverloadWindowP95Ms']:.2f} | {r['minTrialOverloadMedianMs']:.2f}–{r['maxTrialOverloadMedianMs']:.2f} | {r['meanWindowGapLossPercent']:.3f} | {r['meanUtilizationPercent']:.1f} |")
    lines+=['','![Actual matched trial time series](comparison.png)','','## Interpretation','',
        'The plotted delay is the p95 within each received one-second window. The table first takes the median of overload-window p95 values within each trial, then the median across trials. It is not the p95 across all packets. Gap loss is a sequence estimate and mean load includes low-load and recovery phases.','',
        'Baseline uses one shared finite queue. Static and adaptive use separate class queues. Both class-based modes reserve 2 Mbps for the 200 kbps ICU stream, so static may already keep ICU latency low. Adaptive additionally changes borrowing limits; a small latency difference does not prove it is better than static.','',
        'Queue capacity differs in aggregate: one 100-packet leaf for baseline versus three 100-packet leaves for class-based modes. Fixed bottleneck delay stays 5 ms. Background rate fields are ingress rates, not delivered application goodput.','',
        '## Audited adaptive actions','']
    for t in groups['ADAPTIVE']:
        events=[e for e in t['events'] if e['triggerReason']!='EXPERIMENT_START']
        details='; '.join(e['triggerReason']+' → '+e['newProfile']+(' (success)' if e['success'] else ' (FAILED)') for e in events) or 'No in-trial transition recorded'
        lines.append(f"- Trial {t['experimentId']}: {details}.")
    lines+=['','## IoT evidence','']
    for t in selected:
        readings=[d for d in t['devices'] if d.get('latest')]
        lines.append(f"- Trial {t['experimentId']} ({t['mode']}): {len(readings)}/3 devices recorded; sources "+', '.join(d['latest']['sourceIp'] for d in readings)+'.')
    lines+=['','## Raw evidence','']
    for t in trials:
        folder=ROOT/'results'/f"experiment_{t['experimentId']}"
        classes='tc_class.txt' if (folder/'tc_class.txt').exists() else 'tc_class.json'
        lines.append(f"- Trial {t['experimentId']}: [CSV](experiment_{t['experimentId']}/metrics.csv), [queue classes](experiment_{t['experimentId']}/{classes}), [policy events](experiment_{t['experimentId']}/events.json), [IoT](experiment_{t['experimentId']}/iot_devices.json).")
    lines+=['','Training and held-out evaluation are recorded separately in [ml_report.json](ml_report.json). The comparison trials were collected after training and were not used to fit the frozen model.']
    (ROOT/'results/COMPARISON.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(aggregates,indent=2))
if __name__=='__main__':main()
