import unittest, tempfile, json, hashlib
from pathlib import Path
import numpy as np
from localisation import *
from real_scan_benchmark import fnv,check_blob,points,trial
from inject_replay_fault import inject

class Core(unittest.TestCase):
    def test_wrap(self): self.assertAlmostEqual(wrap(3*np.pi),-np.pi)
    def test_compose_between(self):
        a=np.array([4.,2.,.7]);b=np.array([2.,6.,-1.]);np.testing.assert_allclose(compose(a,between(a,b)),b,atol=1e-10)
    def test_transform(self):np.testing.assert_allclose(transform(np.array([[1.,0.]]),[2.,3.,np.pi/2]),[[2,4]],atol=1e-10)
    def test_raycast(self):np.testing.assert_allclose(raycast(np.array([2.,2.,0.]),rect(0,0,4,4),np.array([0.,np.pi/2,np.pi,-np.pi/2])),[2]*4,atol=1e-8)
    def test_nohit(self):self.assertTrue(np.isinf(raycast(np.array([2.,2.,0.]),rect(0,0,4,4),np.array([0.]),1)[0]))
    def test_layout_deterministic(self):np.testing.assert_equal(layout(11,True),layout(11,True))
    def test_layout_changes(self):self.assertNotEqual(len(layout(11,False)),0);self.assertFalse(np.array_equal(layout(11,False),layout(11,True)))
    def test_seeds_disjoint(self):self.assertFalse(set(DEV_SEEDS)&set(EVAL_SEEDS))
    def test_npz_roundtrip(self):
        d=generate(10,'clean',30)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'a.npz';save_npz(p,d);r=load_npz(p);np.testing.assert_equal(d['scan_xy'],r['scan_xy'])
    def test_validation_time(self):
        d=generate(10,'clean',30);d['t'][2]=d['t'][1]
        with self.assertRaises(ValueError):validate(d)
    def test_validation_shape(self):
        d=generate(10,'clean',30);d['scan_xy']=d['scan_xy'][:,:,:1]
        with self.assertRaises(ValueError):validate(d)
    def test_groundtruth_not_estimator_input(self):
        d=generate(10,'clean',24);out,_=run(d);d['reference']+=100;out2,_=run(d)
        for k in out:np.testing.assert_equal(out[k],out2[k])
    def test_event_labels_not_estimator_input(self):
        d=generate(10,'clean',24);out,rec=run(d);d['event'][:]='dropout';o2,r2=run(d)
        np.testing.assert_equal(out['robust'],o2['robust']);self.assertEqual([r['reason'] for r in rec],[r['reason'] for r in r2])
    def test_dropout_rejects(self):
        d=generate(10,'dropout');out,r=run(d);self.assertTrue(all(not row['accepted'] for row,e in zip(r,d['event']) if e=='dropout'))
    def test_delayed_rejects(self):
        d=generate(10,'delayed_scan');out,r=run(d);self.assertTrue(all(row['reason']=='timestamp_invalid' for row,e in zip(r,d['event']) if e=='stale_scan'))
    def test_hysteresis_recovery(self):
        d=generate(10,'dropout');out,r=run(d);s=np.flatnonzero(d['event']=='dropout')[-1]+1;self.assertNotEqual(r[s]['advisory'],'continue');self.assertEqual(r[s+2]['advisory'],'continue')
    def test_degraded_predicts(self):
        d=generate(10,'dropout');out,r=run(d);s=np.flatnonzero(d['event']=='dropout')[0];np.testing.assert_allclose(out['robust'][s],compose(out['robust'][s-1],between(d['odom'][s-1],d['odom'][s])))
    def test_clean_small_error(self):
        d=generate(10,'clean');o,r=run(d);self.assertLess(metrics(d,o,r)['robust']['rmse_m'],.03)
    def test_fault_injection_immutable(self):
        d=generate(10,'clean',40);old=d['scan_xy'].copy();x=inject(d,'dropout',3,5,1.5);np.testing.assert_equal(d['scan_xy'],old);self.assertTrue(np.all(np.isnan(x['scan_xy'][(d['t']>=3)&(d['t']<5)])))
    def test_delay_source_stamp(self):
        d=generate(10,'clean',40);x=inject(d,'delay',3,5,1.5);i=np.flatnonzero(x['event']=='stale_scan')[0];self.assertAlmostEqual(x['t'][i]-x['stamp'][i],1.5)
    def test_hash(self):self.assertEqual(fnv(b'hello'),'4f9f2cab');r=b'abc';check_blob(r,hashlib.sha1(b'blob 3\0abc').hexdigest())
    def test_invalid_blob(self):
        with self.assertRaises(ValueError):check_blob(b'abc','wrong')
    def test_real_range_filter(self):
        r=np.ones(90);r[2]=81.91;r[3]=0; p,a=points(r);self.assertEqual(len(p),88);self.assertTrue(np.all(np.isfinite(p)))
    def test_injection_reproducible(self):
        a=np.linspace(-1.5,1.5,90);p=np.c_[2*np.cos(a),3*np.sin(a)];self.assertEqual(trial(p,a,'mixed',123),trial(p,a,'mixed',123))

try:
    from prepare_bonn import occupancy_points, T_matrix, find_transform, interpolate
    HAVE_ADAPTER=True
except ImportError:HAVE_ADAPTER=False
@unittest.skipUnless(HAVE_ADAPTER,'optional replay dependencies absent')
class Adapter(unittest.TestCase):
    def test_map_origin(self):
        im=np.full((30,30),255);im[:,0]=0;im[0,:]=0
        pts=occupancy_points(im,dict(resolution=.1,origin=[1.,2.,0.],negate=0,occupied_thresh=.65))
        self.assertAlmostEqual(pts[:,0].min(),1.05);self.assertAlmostEqual(pts[:,1].max(),4.95)
    def test_transform_chain(self):
        a=T_matrix([1,0,0],[0,0,0,1]);b=T_matrix([0,2,0],[0,0,0,1]);np.testing.assert_allclose(find_transform([('base','a',a),('a','laser',b)],'laser','base')[:3,3],[1,2,0]);np.testing.assert_allclose(find_transform([('base','a',a)],'base','a'),np.linalg.inv(a))
    def test_no_calibration_fail_closed(self):
        with self.assertRaises(ValueError):find_transform([],'laser','base')
    def test_interpolate_wrap(self):
        p=np.array([[0,0,0,3.1],[1,1,2,-3.1]]);q=interpolate(p,np.array([.5]));np.testing.assert_allclose(q[0,:2],[.5,1.]);self.assertAlmostEqual(abs(q[0,2]),np.pi)
    def test_no_extrapolation(self):
        with self.assertRaises(ValueError):interpolate([[0,0,0,0],[1,0,0,0]],[-1])
if __name__=='__main__':unittest.main()
