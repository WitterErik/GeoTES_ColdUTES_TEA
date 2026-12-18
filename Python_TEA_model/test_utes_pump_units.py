import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np

import plant_costing


class UtesPumpUnitsTests(unittest.TestCase):
    def test_pump_watts_are_converted_for_electricity_and_capacity(self):
        class FakeUTES:
            pass

        geotes = FakeUTES()
        geotes.mode = "continuous"
        geotes.power = np.zeros(8760)
        geotes.power[0:2] = [1.0, -1.0]
        geotes.energy_capacity = 5.0
        geotes.net_energy = 2.5
        geotes.energy_out_tot = 1.0
        geotes.subsurfacePump = SimpleNamespace(W0=np.array([1_000_000.0]))
        geotes.geoTES_size = MagicMock()
        geotes.geoTES_well_flows = MagicMock()
        geotes.geoTES_annual_energy = MagicMock()
        geotes.calculate_subsurface_costs = MagicMock(return_value={
            "hot_well_cost": 10.0,
            "cold_well_cost": 20.0,
            "flowline_cost": 30.0,
            "pump_cost": 40.0,
            "subsurface_capital": 100.0,
            "subsurface_om": 5.0,
            "charge_pump_energy": 500_000.0,
            "discharge_pump_energy": 250_000.0,
            "charge_hours": 1,
            "discharge_hours": 1,
        })

        cycle = MagicMock()
        cycle.Wout0 = 100.0
        cycle.eff0 = 0.2
        cycle.fan0 = 0.1
        cycle.Wout_tot = 5.0
        cycle.Qin_tot = 2.0
        cycle.total_cost = 0.0
        csp = MagicMock()
        csp.total_cost = 0.0
        econ = MagicMock()
        econ.OnM = 0.0
        econ.FCR = 0.1
        econ.ITC = 0.0
        plant = SimpleNamespace(
            csp=csp, power_cycle=cycle, geotes=geotes, economics=econ, n_years=1
        )

        with patch.object(plant_costing, "UTESAdapter", FakeUTES):
            results = plant_costing.calculate_costs(plant, np.zeros(8760))

        self.assertAlmostEqual(results.geotes_max_hours, 10.0)
        self.assertAlmostEqual(results.geotes_max_elec, 0.89)
        self.assertAlmostEqual(results.geotes_capacity_elec, 0.445)
        self.assertAlmostEqual(results.capacity_factor, 100 * 1000 * 4.74 / 89 / 8760)
        self.assertEqual(results.charge_prod_duty[0], 1000.0)
        self.assertEqual(results.discharge_prod_duty[0], 1000.0)
        self.assertEqual(results.charge_pump_energy, 500_000.0)
        self.assertEqual(results.discharge_pump_energy, 250_000.0)
        self.assertAlmostEqual(econ.Eout, 4.74)


if __name__ == "__main__":
    unittest.main()
