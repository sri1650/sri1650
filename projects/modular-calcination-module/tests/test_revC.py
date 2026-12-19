import unittest,math
from models.revC import process,travel,support_cost,synthetic,virtual_campaign,CAD
class RevC(unittest.TestCase):
    def test_mass_balance(self):
        for p in [0,.5,1]:
            for c in [0,.5,1]: self.assertAlmostEqual(process(purity=p,conversion=c)['mass_balance_kg_h'],0,places=12)
    def test_full_conversion(self):self.assertAlmostEqual(process(purity=1,conversion=1)['co2_kg_h'],.43971,places=4)
    def test_zero_feed(self):self.assertEqual(process(0)['reaction_W'],0);self.assertIsNone(process(0)['modelled_kWh_kg_CO2'])
    def test_energy_balance(self):
        r=process(recovery=.5); self.assertAlmostEqual(r['modelled_total_W'],r['reaction_W']+r['sensible_W']-r['recovered_W']+r['radial_W'])
    def test_recovery(self): self.assertLess(process(recovery=.5)['modelled_total_W'],process()['modelled_total_W'])
    def test_insulation(self): self.assertLess(process(thickness_mm=75)['radial_W'],process(thickness_mm=25)['radial_W'])
    def test_invalid(self):
        with self.assertRaises(ValueError):process(conversion=1.1)
    def test_travel(self):self.assertAlmostEqual(travel()['uniform_growth_mm'],10.2784,places=4);self.assertGreater(travel()['net_axial_margin_mm'],0)
    def test_cost_allocation(self):
        a=support_cost(1,'fabricated');b=support_cost(100,'fabricated');self.assertAlmostEqual(a['setup_per_unit_GBP'],100*b['setup_per_unit_GBP']);self.assertLess(b['support_set_GBP'],a['support_set_GBP'])
    def test_cad(self):self.assertTrue(CAD['valid_step']);self.assertEqual(CAD['positive_intersections'],[]);self.assertEqual(CAD['solid_count'],40)
    def test_nominal(self):self.assertTrue(all(v is None for v in synthetic('nominal',1000)[-1].values()))
    def test_campaign(self):
        rows=virtual_campaign();self.assertEqual(len(rows),180);self.assertTrue(all(r['pass'] for r in rows))
if __name__=='__main__':unittest.main()
