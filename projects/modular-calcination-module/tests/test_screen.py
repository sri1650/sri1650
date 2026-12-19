import math, unittest
from models.screen import thermal, mechanics, flow, strain, P
class ScreenTests(unittest.TestCase):
    def test_energy_balance(self):
        for t in [25,50,75,100]: self.assertLess(abs(thermal(t)['balance_error_W']),1e-7)
    def test_thickness_trend(self):
        self.assertGreater(thermal(25)['radial_loss_W'],thermal(75)['radial_loss_W'])
        self.assertGreater(thermal(25)['shell_C'],thermal(75)['shell_C'])
    def test_equal_temperature(self): self.assertAlmostEqual(thermal(75,hot_C=20)['radial_loss_W'],0)
    def test_conductivity_trend(self): self.assertGreater(thermal(75,.2)['radial_loss_W'],thermal(75,.08)['radial_loss_W'])
    def test_thermal_bounds(self): self.assertTrue(20<thermal(75)['shell_C']<900)
    def test_zero_flow(self): self.assertEqual(flow(0)['total_Pa'],0)
    def test_hagen_poiseuille(self):
        r=flow(50,K=0); d=P['tube_id_mm']/1000; q=r['hot_actual_L_min']/60000; L=P['tube_length_mm']/1000
        self.assertAlmostEqual(r['major_Pa'],128*r['viscosity_Pa_s']*L*q/(math.pi*d**4),places=10)
    def test_pressure_trend(self): self.assertGreater(flow(100)['total_Pa'],flow(50)['total_Pa'])
    def test_uniform_growth(self): self.assertAlmostEqual(mechanics(900,900)['free_growth_mm'],800*strain(900))
    def test_zero_expansion(self): self.assertAlmostEqual(mechanics(20,20)['free_growth_mm'],0)
    def test_payload_trend(self): self.assertGreater(mechanics(payload_kg=4)['udl_bending_MPa'],mechanics(payload_kg=0)['udl_bending_MPa'])
    def test_invalid_inputs(self):
        with self.assertRaises(ValueError): thermal(0)
        with self.assertRaises(ValueError): flow(-1)
if __name__=='__main__': unittest.main()
