from datetime import datetime,timezone,timedelta
import tempfile
import unittest
from pathlib import Path
from train import records_to_features_labels,load_from_csv,train_trials

def records(experiment, count):
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    return [{'experimentId':experiment,'windowStart':(start+timedelta(seconds=i)).isoformat(),
        'bottleneckUtilization':.95 if 20<=i<55 else .25,'icuPacketsReceived':125,
        'icuLossRate':0,'icuDelayMeanMs':8} for i in range(count)]

class TrainingTests(unittest.TestCase):
    def test_windows_never_cross_trial_boundary(self):
        X,y=records_to_features_labels(records(1,10)+records(2,10))
        self.assertEqual(len(X),0)
    def test_exact_horizon_includes_last_valid_window(self):
        X,y=records_to_features_labels(records(1,15))
        self.assertEqual(len(X),1)
    def test_missing_second_invalidates_window(self):
        rows=records(1,16);rows.pop(8)
        self.assertEqual(len(records_to_features_labels(rows)[0]),0)
    def test_csv_preserves_text(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'data.csv';path.write_text('experimentId,windowStart,activePolicy,icuLossRate\n1,2026-01-01T00:00:00Z,BASELINE,0.1\n')
            row=load_from_csv(path)[0]
            self.assertEqual(row['activePolicy'],'BASELINE');self.assertEqual(row['icuLossRate'],.1)
    def test_train_validation_test_are_separate_trials(self):
        clf,report=train_trials(records(1,90)+records(2,90)+records(3,90))
        self.assertEqual(report['splitExperiments'],{'train':[1],'validation':[2],'test':[3]})
        self.assertIsNotNone(report['results']['test']['f1'])
    def test_single_class_training_is_rejected(self):
        rows=records(1,90)+records(2,90)+records(3,90)
        for row in rows:row['bottleneckUtilization']=.2
        with self.assertRaises(ValueError):train_trials(rows)

if __name__=='__main__':unittest.main()
