"""Focused regression checks. Run: python -m unittest -v test_simulate.py"""
import unittest
import numpy as np
from simulate import simulate, thresholds_from_healthy, PARAM, I, SCENARIOS, metrics

class TestServoStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.thresholds,_=thresholds_from_healthy()
    def test_reproducibility(self):
        a,on,p=simulate(4200,"combined","aware",self.thresholds)
        b,on2,p2=simulate(4200,"combined","aware",self.thresholds)
        self.assertEqual(on,on2);self.assertEqual(p,p2)
        np.testing.assert_allclose(a,b,rtol=0,atol=0,equal_nan=True)
    def test_healthy_policies_are_equivalent(self):
        base,on,_=simulate(4201,"healthy","PID",self.thresholds)
        for controller in ("redundant","aware"):
            b,_,_=simulate(4201,"healthy",controller,self.thresholds)
            np.testing.assert_allclose(b,base,rtol=0,atol=0,equal_nan=True)
        self.assertFalse(metrics(base,on,"healthy",.002)["any_nominal_alarm"])
    def test_dropout_is_observed_and_baseline_stops(self):
        base,on,_=simulate(4202,"encoder_dropout","PID",self.thresholds)
        a,_,_=simulate(4202,"encoder_dropout","aware",self.thresholds)
        r,_,_=simulate(4202,"encoder_dropout","redundant",self.thresholds)
        post=base[:,0]>=on
        self.assertTrue(np.all(np.isnan(base[post,I["primary_pos"]])))
        self.assertTrue(np.all(base[post,I["position_command_suspended"]]==1))
        self.assertTrue(np.all(a[post,I["backup_used"]]==1))
        self.assertTrue(np.all(a[post,I["position_command_suspended"]]==0))
        np.testing.assert_allclose(a,r,rtol=0,atol=0,equal_nan=True)
    def test_finite_and_bounded_actuation(self):
        for scenario in SCENARIOS:
            for ctrl in ("PID","redundant","aware"):
                a,on,p=simulate(4203,scenario,ctrl,self.thresholds)
                self.assertTrue(np.all(np.isfinite(a[:,[I["load_pos"],I["motor_pos"],I["command_current"],I["load_vel"],I["eta_est"]]])))
                self.assertLessEqual(np.max(np.abs(a[:,I["command_current"]])),PARAM["imax"]+1e-10)
                self.assertGreaterEqual(np.min(a[:,I["eta_est"]]),.52)
                self.assertLessEqual(np.max(a[:,I["eta_est"]]),1.0)
                self.assertLessEqual(np.max(np.abs(a[:,I["load_comp_Nm"]])),1.2+1e-10)
    def test_matched_trial_inputs(self):
        a,on,p=simulate(4204,"combined","PID",self.thresholds)
        b,on2,p2=simulate(4204,"combined","aware",self.thresholds)
        self.assertEqual(on,on2);self.assertEqual(p,p2)
        np.testing.assert_allclose(a[:,I["reference"]],b[:,I["reference"]],rtol=0,atol=0)
        np.testing.assert_allclose(a[:,I["truth_eta"]],b[:,I["truth_eta"]],rtol=0,atol=0)
        np.testing.assert_allclose(a[:,I["truth_external_Nm"]],b[:,I["truth_external_Nm"]],rtol=0,atol=0)

if __name__=="__main__":unittest.main()
