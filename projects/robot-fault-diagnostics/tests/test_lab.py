import unittest, math
from robot_lab import *
class LabTests(unittest.TestCase):
    def test_seed_reproducible(self): self.assertEqual(simulate('network',1000),simulate('network',1000))
    def test_time_order(self): self.assertEqual([r['t'] for r in simulate('normal',1)[0]],list(range(DURATION)))
    def test_stationary_noise(self): self.assertTrue(all(r['can_errors']==0 for r in simulate('normal',1)[0]))
    def test_schema(self): self.assertEqual(list(simulate('normal',1)[0][0]),FIELDS)
    def test_no_case_label_leak(self): self.assertNotIn('case',FIELDS); self.assertNotIn('fault',FIELDS)
    def test_mixed_hypotheses(self): self.assertEqual(evaluate('mixed',1000)[0]['predicted'],'can_bus+network')
    def test_unknown_escalates(self): self.assertEqual(evaluate('unknown',1000)[0]['predicted'],'unknown')
    def test_streak_rejects_spike(self):
        log,_=simulate('normal',1); log[20]['rtt_ms']=900; log[20]['link_age_s']=4; self.assertFalse(triage(log))
    def test_normal(self): self.assertTrue(evaluate('normal',1000)[0]['pass'])
    def test_splits_disjoint(self): self.assertFalse(set(TRAIN)&set(HOLDOUT))
    def test_all_development_cases(self):
        for case in CASES:
            with self.subTest(case=case): self.assertTrue(evaluate(case,0)[0]['pass'])
    def test_finite_motion(self): self.assertTrue(all(math.isfinite(r['x_m']) for r in simulate('drive',1)[0]))
    def test_tower_no_premature_clear(self):
        _,_,ev=evaluate('tower',0); self.assertFalse(any(e['event']=='clear' and e['t']<END for e in ev))
    def test_csv_roundtrip(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'log.csv'; log,_=simulate('mixed',5); csv_write(p,log); self.assertEqual(triage(log),triage(read_telemetry(p)))
    def test_gap_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'log.csv'; log,_=simulate('normal',5); csv_write(p,log[:10]+log[11:]); self.assertRaises(ValueError,read_telemetry,p)
if __name__=='__main__': unittest.main()
