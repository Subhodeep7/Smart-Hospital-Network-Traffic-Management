#!/usr/bin/env python3
"""Train on complete trials; validation/test trials never share sliding windows."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import urllib.request
import numpy as np
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import precision_score, recall_score, f1_score, roc_auc_score, confusion_matrix

BASE=Path(__file__).resolve().parent
FEATURE_NAMES=['util_mean','util_std','util_max','icu_delay_mean','icu_delay_std','icu_delay_p95',
    'icu_jitter_mean','icu_jitter_std','icu_loss_mean','icu_loss_max','lab_throughput_mean',
    'guest_throughput_mean','queue_backlog_mean','queue_backlog_max','window_size']


def extract_features(window):
    def values(key):return [float(r[key]) for r in window if r.get(key) is not None]
    def mean(v):return float(np.mean(v)) if v else 0.
    def std(v):return float(np.std(v)) if len(v)>1 else 0.
    def maxv(v):return float(max(v)) if v else 0.
    u=values('bottleneckUtilization');d=values('icuDelayMeanMs');j=values('icuJitterMs');l=values('icuLossRate');q=values('queueBacklogBytes')
    return [mean(u),std(u),maxv(u),mean(d),std(d),mean(values('icuDelayP95Ms')),mean(j),std(j),mean(l),maxv(l),
        mean(values('labThroughputMbps')),mean(values('guestThroughputMbps')),mean(q),maxv(q),len(window)]


def compute_label(future):
    return int(any((r.get('bottleneckUtilization') or 0)>.85 or (r.get('icuLossRate') or 0)>.01 for r in future))


def records_to_features_labels(records,window_size=10,horizon=5):
    groups={}
    for r in records:groups.setdefault(r['experimentId'],[]).append(r)
    X,y=[],[]
    for group in groups.values():
        group=sorted(group,key=lambda r:r['windowStart'])
        for i in range(window_size,len(group)-horizon+1):
            segment=group[i-window_size:i+horizon]
            times=[datetime.fromisoformat(r['windowStart'].replace('Z','+00:00')).timestamp() for r in segment]
            if any(abs(b-a-1)>.1 for a,b in zip(times,times[1:])):continue
            if any(r.get('bottleneckUtilization') is None or r.get('icuPacketsReceived') is None for r in segment):continue
            X.append(extract_features(group[i-window_size:i]));y.append(compute_label(group[i:i+horizon]))
    return np.array(X,dtype=np.float32).reshape((-1,len(FEATURE_NAMES))),np.array(y,dtype=np.int32)


def load_from_csv(path):
    strings={'windowStart','activePolicy','phase'}
    records=[]
    with open(path,newline='',encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            records.append({k:(v if k in strings else float(v)) if v not in ('','None','null') else None for k,v in row.items()})
    return records


def train_trials(records,seed=42):
    ids=sorted(set(r['experimentId'] for r in records))
    if len(ids)<3:raise ValueError('At least three independent experiments are required (train/validation/test).')
    test_n=max(1,len(ids)//5);val_n=max(1,len(ids)//5)
    split_ids={'train':ids[:-(test_n+val_n)],'validation':ids[-(test_n+val_n):-test_n],'test':ids[-test_n:]}
    splits={name:records_to_features_labels([r for r in records if r['experimentId'] in group]) for name,group in split_ids.items()}
    X,y=splits['train']
    if len(X)<30 or len(np.unique(y))<2:raise ValueError('Need at least 30 training windows including both uncongested and congested labels.')
    clf=RandomForestClassifier(n_estimators=100,max_depth=8,min_samples_leaf=3,class_weight='balanced',random_state=seed,n_jobs=2)
    clf.fit(X,y)
    results={}
    index=list(clf.classes_).index(1)
    for name in ('validation','test'):
        Xs,ys=splits[name]
        if len(Xs)==0:raise ValueError(f'No valid contiguous windows in {name} trials')
        probability=clf.predict_proba(Xs)[:,index]
        predicted=(probability>=.7).astype(int)
        results[name]={'samples':len(ys),'positiveLabels':int(sum(ys)),
            'precision':float(precision_score(ys,predicted,zero_division=0)),
            'recall':float(recall_score(ys,predicted,zero_division=0)),
            'f1':float(f1_score(ys,predicted,zero_division=0)),
            'aucRoc':float(roc_auc_score(ys,probability)) if len(np.unique(ys))>1 else None,
            'confusionMatrix':confusion_matrix(ys,predicted,labels=[0,1]).tolist()}
    report={'trainedAt':datetime.now(timezone.utc).isoformat(),'splitExperiments':split_ids,
        'featureWindowSeconds':10,'horizonSeconds':5,'decisionThreshold':.7,
        'label':'any utilization > 0.85 or ICU sequence-gap loss > 0.01 in next five seconds',
        'trainingSamples':len(y),'results':results,
        'featureImportances':dict(zip(FEATURE_NAMES,map(float,clf.feature_importances_))),
        'limitations':'Same emulated topology and workload family; independent trials, not clinical or cross-network validation.'}
    return clf,report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--api',default='http://127.0.0.1:8080')
    p.add_argument('--experiments',nargs='+',type=int)
    p.add_argument('--csv',nargs='+')
    p.add_argument('--model-dir',type=Path,default=BASE/'models')
    p.add_argument('--results-dir',type=Path,default=BASE.parent/'results')
    p.add_argument('--seed',type=int,default=42)
    a=p.parse_args();records=[]
    if a.csv:
        for path in a.csv:records.extend(load_from_csv(path))
    elif a.experiments:
        for exp in a.experiments:
            with urllib.request.urlopen(f'{a.api}/api/metrics/{exp}',timeout=20) as response:records.extend(json.loads(response.read()))
    else:p.error('Provide --experiments or --csv')
    clf,report=train_trials(records,a.seed)
    a.model_dir.mkdir(parents=True,exist_ok=True);a.results_dir.mkdir(parents=True,exist_ok=True)
    path=a.model_dir/'rf_model.joblib';joblib.dump(clf,path)
    report['modelVersion']='rf-'+hashlib.sha256(path.read_bytes()).hexdigest()[:10]
    (a.model_dir/'feature_names.json').write_text(json.dumps(FEATURE_NAMES))
    (a.model_dir/'metadata.json').write_text(json.dumps(report,indent=2))
    (a.results_dir/'ml_report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
