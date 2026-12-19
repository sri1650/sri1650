import unittest
from models.local_fea import radial,beam
from models.screen import mechanics
class LocalFE(unittest.TestCase):
    def test_heat_balance(self): self.assertLess(abs(radial(60)[0]['balance_W']),1e-6)
    def test_thermal_exact(self): self.assertLess(abs(radial(120)[0]['error_K']),.01)
    def test_radial_convergence(self): self.assertLess(abs(radial(60)[0]['error_K']),abs(radial(15)[0]['error_K']))
    def test_cooling_trend(self): self.assertLess(radial(60)[0]['outer_K'],min(radial(60,8,0)[0]['outer_K'],radial(60,0,.8)[0]['outer_K']))
    def test_beam_equivalence(self):
        b=beam(32)[0]; a=mechanics(); self.assertAlmostEqual(b['peak_nodal_deflection_mm'],a['udl_deflection_mm'],places=8); self.assertAlmostEqual(b['peak_end_bending_MPa'],a['udl_bending_MPa'],places=7)
    def test_beam_balance(self): self.assertLess(abs(beam(32,True)[0]['force_balance_N']),1e-6)
    def test_beam_refinement(self): self.assertLess(abs(beam(32,True)[0]['peak_nodal_deflection_mm']-beam(64,True)[0]['peak_nodal_deflection_mm']),1e-7)
    def test_beam_payload(self): self.assertGreater(beam(32,True,4)[0]['peak_end_bending_MPa'],beam(32,True,0)[0]['peak_end_bending_MPa'])
