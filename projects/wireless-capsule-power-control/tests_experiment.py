"""Targeted v0.4 checks: nominal deterministic episodes, no sensitivity cohort."""
from __future__ import annotations
import json
from pathlib import Path
import unittest
import numpy as np
from power_schedule import AWAKE,BOOT,BROWNOUT,LocalScheduler,PowerSystem
from predictions import healthy_reference_metrics
from run_experiments import ROOT,apply_condition,configuration,make_jobs,verify_core
from scheduling_core import simulate


class ExperimentChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=configuration();cls.protocol=json.loads((ROOT/'protocol.json').read_text())
        cls.conditions={c['id']:c for c in cls.protocol['conditions']};cls.short={};cls.seed=4047717
        for name in ('baseline','wake_2','wake_10','startup_25','startup_100','startup_200','startup_400'):
            p=apply_condition(cls.base,cls.conditions[name],cls.protocol)
            p.update(duration_s=4.,final_window_start_s=3.)
            cls.short[name]=simulate('pid__periodic_sleep','nominal',p,cls.seed)

    def test_preserved_core_and_default_configuration_are_byte_identical(self):
        self.assertEqual(set(verify_core()),{'control.py','legacy_core_v02.py','power_schedule.py','scheduling_core.py','worlds.py','feasibility.py','requirements.txt','config.json'})

    def test_wake_domain_has_a_strict_restart_reserve_boundary(self):
        p=dict(self.base);reserve=.5*p['capacitance_F']*(p['voltage_restart_V']**2-p['voltage_brownout_V']**2)
        self.assertAlmostEqual(reserve,.011,places=14)
        PowerSystem(dict(p,wake_energy_scale=10.))
        with self.assertRaises(ValueError):PowerSystem(dict(p,wake_energy_scale=12.))
        direct=PowerSystem(p).restart-PowerSystem(p).emin
        with self.assertRaises(ValueError):PowerSystem(dict(p,boot_energy_J=direct,wake_energy_scale=1.))
        PowerSystem(dict(p,boot_energy_J=float(np.nextafter(direct,0.)),wake_energy_scale=1.))

    def test_one_factor_overrides_preserve_nominal_scheduler_knowledge(self):
        baseline=apply_condition(self.base,self.conditions['baseline'],self.protocol)
        for cid,expected in [('wake_2',{'wake_energy_scale'}),('startup_100',{'wake_duration_scale'})]:
            p=apply_condition(self.base,self.conditions[cid],self.protocol)
            self.assertEqual({k for k in p if p[k]!=baseline[k]},expected)
        plans=[]
        for c in self.conditions.values():
            p=apply_condition(self.base,c,self.protocol);s=LocalScheduler('periodic_sleep',p)
            self.assertEqual(p['boot_energy_J'],.001);self.assertEqual(p['boot_duration_s'],.05)
            s.tick(0,True,3.3,.09);s.notify_sent(0);plans.append(s.sleep_plan(0))
        self.assertEqual(set(plans),{(9,10)})

    def test_job_plan_is_complete_paired_and_deduplicates_baseline(self):
        reference=make_jobs('reference',self.base,self.protocol,20)
        full=make_jobs('sensitivity',self.base,self.protocol,20)
        quick=make_jobs('sensitivity',self.base,self.protocol,3)
        self.assertEqual(len(reference),21);self.assertEqual(len(full),1680);self.assertEqual(len(quick),252)
        self.assertEqual(sum(j['trace'] for j in full),30)
        self.assertEqual(len({j['case_id'] for j in full}),1680)
        for family in self.protocol['families']:
            for draw in range(20):
                jj=[j for j in full if j['scenario']==family and j['draw']==draw]
                self.assertEqual(len(jj),28);self.assertEqual(len({j['seed'] for j in jj}),1)
                self.assertEqual(len({json.dumps(j['nuisance_parameters'],sort_keys=True) for j in jj}),1)
                for j in jj:
                    self.assertNotIn('wake_energy_scale',j['nuisance_parameters'])
                    self.assertNotIn('wake_duration_scale',j['nuisance_parameters'])
                    self.assertAlmostEqual(j['params']['boot_energy_J']*j['params']['wake_energy_scale']*1000,j['wake_mJ'])
                    self.assertAlmostEqual(j['params']['boot_duration_s']*j['params']['wake_duration_scale']*1000,j['startup_ms'])
        self.assertEqual(sum(j['policy']=='fixed20' and j['condition']!='baseline' for j in full),0)
        self.assertEqual(len({j['condition'] for j in full if j['controller']=='mpc'}),3)

    def test_nominal_wake_cost_ledger_and_world_identity(self):
        signatures=set()
        for cid,(m,tr) in self.short.items():
            signatures.add(m['world_signature']);cost=self.conditions[cid]['wake_mJ']*.001
            self.assertAlmostEqual(m['wake_energy_J'],m['boot_count']*cost,places=13)
            self.assertLess(m['max_energy_balance_residual_J'],2.e-10)
            self.assertEqual(m['brownout_events'],0)
            durations=sum(m[k] for k in ('awake_time_s','boot_time_s','scheduled_sleep_time_s','brownout_time_s'))
            self.assertAlmostEqual(durations,4.,places=11)
        self.assertEqual(len(signatures),1)

    def test_healthy_short_episodes_match_independent_analytical_accounting(self):
        metrics=('electronics_energy_J','awake_energy_J','boot_idle_energy_J','sleep_energy_J','packet_energy_J','wake_energy_J',
                 'awake_time_s','boot_time_s','scheduled_sleep_time_s','packets_sent','boot_count','scheduled_wakes')
        for cid,(observed,tr) in self.short.items():
            expected=healthy_reference_metrics(self.base,self.conditions[cid],'periodic_sleep',duration_s=4.)
            for key in metrics:
                with self.subTest(condition=cid,metric=key):self.assertAlmostEqual(observed[key],expected[key],places=10)

    def test_faster_boot_waits_awake_and_long_boot_reduces_cadence(self):
        a,ta=self.short['baseline'];b,tb=self.short['startup_25']
        for key in ('energy_J','packet_sent','position_m','force_N'):
            np.testing.assert_allclose(ta[key],tb[key],atol=1.e-12,rtol=0.)
        self.assertAlmostEqual(a['electronics_energy_J'],b['electronics_energy_J'],places=12)
        self.assertGreater(b['awake_time_s'],a['awake_time_s']);self.assertLess(b['boot_time_s'],a['boot_time_s'])
        for cid,gap in [('baseline',.5),('startup_25',.5),('startup_100',.55),('startup_200',.65),('startup_400',.85)]:
            m,tr=self.short[cid];sent=tr['time_s'][tr['packet_sent']>.5]
            np.testing.assert_allclose(np.diff(sent),gap,atol=2.e-12,rtol=0.)

    def test_finite_40_second_wake_prediction_counts_terminal_packet(self):
        observed={}
        for cid in ('baseline','wake_2'):
            p=apply_condition(self.base,self.conditions[cid],self.protocol)
            m,_=simulate('pid__periodic_sleep','nominal',p,self.seed,store_trace=False)
            expected=healthy_reference_metrics(self.base,self.conditions[cid],'periodic_sleep')
            self.assertEqual(m['packets_sent'],81);self.assertEqual(m['scheduled_wakes'],80)
            self.assertAlmostEqual(m['electronics_energy_J'],expected['electronics_energy_J'],places=10);observed[cid]=m
        self.assertAlmostEqual(observed['wake_2']['electronics_energy_J']-observed['baseline']['electronics_energy_J'],.08,places=11)

    def test_admissible_cost_does_not_guarantee_boot_and_packet(self):
        p=dict(self.base,wake_energy_scale=10.)
        e=PowerSystem(p);e.energy=e.initial=e.restart+e.sleep*.05
        e.enter_sleep(0.,.05,.10);e.advance(0.,.05,0.)
        # The retention interval leaves exactly the restart reserve. A legal
        # 10mJ wake then leaves too little energy for the full50ms boot.
        self.assertAlmostEqual(e.energy,e.restart,places=14)
        self.assertTrue(e.request_scheduled_wake(.05))
        e.advance(.05,.05,0.)
        self.assertGreaterEqual(e.boot_aborts,1);self.assertEqual(e.mode,BROWNOUT)
        self.assertFalse(e.transmit())
        self.assertLess(e.max_balance_residual,2.e-10)

if __name__=='__main__':unittest.main(verbosity=2)
