#!/usr/bin/env python3
"""Re-evaluate the saved model only on the metadata-designated held-out experiment."""
import argparse,json,hashlib
from pathlib import Path
import joblib
import numpy as np
from sklearn.metrics import precision_score,recall_score,f1_score,roc_auc_score,confusion_matrix,accuracy_score
from ml_adapter import load_contract
from run_demo import PORTAL

def evaluate(portal):
    training,names,metadata,digest,config=load_contract(portal)
    split=metadata['splitExperiments']; test=set(split['test'])
    assert test and test.isdisjoint(split['train']) and test.isdisjoint(split['validation'])
    records=[]; sources={}
    for experiment in sorted(test):
        path=portal/f'results/experiment_{experiment}/metrics.json'
        data=json.loads(path.read_text())
        assert all(r['experimentId']==experiment for r in data)
        sources[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest(); records.extend(data)
    X,y=training.records_to_features_labels(records,metadata['featureWindowSeconds'],metadata['horizonSeconds'])
    model=joblib.load(portal/'ml-service/models/rf_model.joblib')
    probability=model.predict_proba(X)[:,list(model.classes_).index(1)]
    predicted=(probability>=metadata['decisionThreshold']).astype(int)
    return dict(scope='Original Linux held-out trial only; not ns-3 accuracy',modelVersion=metadata['modelVersion'],
                modelSha256=digest,splitExperiments=split,sources=sources,samples=len(y),positiveLabels=int(sum(y)),
                accuracy=float(accuracy_score(y,predicted)),precision=float(precision_score(y,predicted,zero_division=0)),
                recall=float(recall_score(y,predicted,zero_division=0)),f1=float(f1_score(y,predicted,zero_division=0)),
                aucRoc=float(roc_auc_score(y,probability)) if len(np.unique(y))>1 else None,
                confusionMatrix=confusion_matrix(y,predicted,labels=[0,1]).tolist(),
                preprocessing='Original train.records_to_features_labels; float32; no fit or retraining')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--portal',type=Path,default=PORTAL);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); report=evaluate(a.portal); a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
