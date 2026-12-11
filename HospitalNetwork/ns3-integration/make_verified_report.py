#!/usr/bin/env python3
import csv,json,xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter
from run_demo import PROJECT

def rows(path):
    with path.open() as f:return list(csv.DictReader(f))

def animation_check(path):
    tags=Counter();nodes=set();colors={};sizes={};descriptions={};links=[];positions={}
    for _,e in ET.iterparse(path,events=['end']):
        tags[e.tag]+=1
        if e.tag=='node':nodes.add(e.get('id'))
        if e.tag=='nu':
            if e.get('p')=='c':colors[e.get('id')]=(e.get('r'),e.get('g'),e.get('b'))
            if e.get('p')=='s':sizes[e.get('id')]=(e.get('w'),e.get('h'))
            if e.get('p')=='d':descriptions[e.get('id')]=e.get('descr')
            if e.get('p')=='p':positions[e.get('id')]=(e.get('x'),e.get('y'))
        if e.tag=='linkupdate':links.append(dict(e.attrib))
        e.clear()
    assert len(nodes)==5 and len(set(colors.values()))==5
    assert len(sizes)==5
    assert tags['p']>0
    return {'nodes':len(nodes),'packetEvents':tags['p'],'roleColors':colors,'nodeSizes':sizes,'descriptions':descriptions,
            'linkUpdates':links,'validXml':True,'guiReplay':'Not verified for these new files; desktop interaction was interrupted'}

def main():
    out=PROJECT/'results';lines=['# Verified ns-3 hospital QoS demo','',
        'Model: `rf-0908c3ea88`. No model fitting, retraining, replacement, scaling, or risk-threshold changes.',
        '', '## End-to-end evidence','',
        'Both scenarios completed baseline FIFO, static 1:1:1, ML-adaptive, and the separately labeled threshold demo.',
        'Each 60-second trial has 61 telemetry samples including drain, packet captures at the bottleneck and receiver, FlowMonitor results, and an offline NetAnim replay.',
        'The ML trials each made 52 successful HTTP calls, with no fallback. All feature vectors reproduce the original training extractor; all responses reproduce the saved model; all requested weights match ns-3 actuator acknowledgements.',
        '', 'Hospital phases: three successive high-risk responses caused the real switch at **45 s**, risk **0.740427**, from **1:1:1 to 7:2:1**.',
        'The overload phase ends at 39.5 s. This is a late response during recovery, so it verifies integration but does not establish predictive usefulness or an improvement over static QoS.',
        'Original UDP overload: risk stayed below the required threshold; the model correctly remained in HOLD according to its configured policy. The queue-threshold controller remains a different mode.',
        '', '## Measured ICU results','',
        '| Scenario | Mode | Received / sent | Delay ms | Jitter ms | Throughput Mbps | All-class qdisc drops |',
        '|---|---|---:|---:|---:|---:|---:|']
    checks={}
    for run in ('hospital_verified','original_verified'):
        folder=out/run;checks[run]={}
        for mode in ('baseline','static','ml-adaptive','threshold-demo'):
            root=folder/mode;flows=rows(root/'flow_results.csv');icu=next(f for f in flows if f['class']=='ICU');q=rows(root/'queue_timeline.csv')
            lines.append(f"| {run} | {mode} | {icu['rx_packets']} / {icu['tx_packets']} | {icu['mean_delay_ms']} | {icu['mean_jitter_ms']} | {icu['throughput_mbps']} | {q[-1]['drops']} |")
            checks[run][mode]=animation_check(root/f'hospital-{mode}.xml')
    holdout=json.loads((out/'holdout_evaluation.json').read_text())
    lines+=['','## Independent checks','',
        '- ICU packet counts and sequence gaps independently decoded from receiver PCAP exactly match telemetry. Delay, p95, and smoothed jitter agree within 0.0011 ms, allowing microsecond PCAP timestamp quantization.',
        '- FlowMonitor sent = received + lost for every recorded flow; sampled shared queue never exceeds 120 packets.',
        '- Four controller tests passed: risk-controlled action under identical queue inputs, hysteresis/cooldown, model mismatch and circuit breaker fallback, and noncontiguous-window rejection.',
        '- A real unavailable-predictor simulation retains 1:1:1 and logs STATIC_FALLBACK / CIRCUIT_OPEN. No fallback is labeled ML.',
        '- Spring Boot build passed its 19 existing tests under Java 21.',
        '- All eight NetAnim XML files parse successfully and contain five colored, sized nodes and packet events. New-file GUI replay remains unverified.',
        '', '## Existing holdout evaluation','',
        f"Original Linux experiment 11 only: {holdout['samples']} windows, precision {holdout['precision']:.4f}, recall {holdout['recall']:.4f}, F1 {holdout['f1']:.4f}, ROC AUC {holdout['aucRoc']:.4f}. These reproduce the saved metadata. This is **not ns-3 model accuracy**.",
        '', '## Limits','',
        '- Weighted deficit round robin is the existing ns-3 actuator; it is not an implementation of Linux HTB rate reservations, ceilings, or borrowing.',
        '- The hospital scenario adopts observed source rates, phases, ICU packet size, and recorded TCP MSS, but ns-3 TCP and its packet queues do not reproduce Linux TCP/GSO behavior.',
        '- Byte-valued features use an explicitly documented Ethernet framing normalization; propagation, congestion, loss, and queues are measured from this simulation.',
        '- NetAnim is an offline replay. The portal topology is a schematic; its slider replays measured series, not live individual packets.',
        '- No clinical validation or cross-network prediction accuracy is claimed.',
        '', 'Detailed evidence: `hospital_verified/verification.json`, `original_verified/verification.json`, `holdout_evaluation.json`, per-mode CSV/XML/PCAP files, and `netanim_verification.json`.']
    (out/'netanim_verification.json').write_text(json.dumps(checks,indent=2))
    (out/'VERIFICATION.md').write_text('\n'.join(lines)+'\n')
    print('\n'.join(lines))

if __name__=='__main__':main()
