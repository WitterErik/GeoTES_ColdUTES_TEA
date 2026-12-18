from pathlib import Path
import sys

import numpy as np


def _find_utes_package_root():
    import user_inputs

    configured = getattr(user_inputs, "utes_package_root", None)
    candidates = []
    if configured:
        candidates.append(Path(configured))

    repo_root = Path(__file__).resolve().parent.parent
    candidates.append(repo_root / "FY25_DMA_Initiative_Cold_UTES" / "TEA Codes")

    for candidate in candidates:
        if (candidate / "components" / "UTES_class.py").exists():
            return candidate
    return None


UTES_PACKAGE_ROOT = _find_utes_package_root()
if UTES_PACKAGE_ROOT is not None:
    sys.path.insert(0, str(UTES_PACKAGE_ROOT))

try:
    from components.UTES_class import UTES
    from components.piping_class import Pipes
    from components.pumping_class import Pump
except ImportError as exc:
    UTES = None
    Pipes = None
    Pump = None
    UTES_IMPORT_ERROR = exc
else:
    UTES_IMPORT_ERROR = None


class UTESAdapter:
    """Adapt the external cold-UTES UTES class to MainCode's GeoTES interface."""

    def __init__(
        self,
        recovery,
        Tinit,
        flowrate,
        Qmax,
        props,
        fluid,
        nY,
        reversible_wells=False,
    ):
        if UTES is None:
            location = (
                str(UTES_PACKAGE_ROOT)
                if UTES_PACKAGE_ROOT is not None
                else "FY25_DMA_Initiative_Cold_UTES/TEA Codes"
            )
            raise ImportError(
                "The UTES backend could not be imported. "
                f"Install its dependencies and ensure the package is at {location}. "
                f"Original import error: {UTES_IMPORT_ERROR}"
            )

        if isinstance(flowrate, dict):
            hot_flow = float(flowrate.get("production", flowrate.get("P", 80.0)))
            cold_flow = float(flowrate.get("injection", flowrate.get("I", 40.0)))
        else:
            hot_flow = float(flowrate)
            cold_flow = float(flowrate)

        definitions = {
            "type": "RTES",
            "recovery": float(recovery),
            "depth": float(props.get("depth", 500.0)),
            "width": float(props.get("width", 500.0)),
            "length": float(props.get("length", 160.0)),
            "thickness": float(props.get("thickness", 150.0)),
            "permeability": float(props.get("permeability", 5e-11)),
            "porosity": float(props.get("void", props.get("porosity", 0.32))),
            "rho_s": float(props.get("rho", 2350.0)),
            "cs": float(props.get("cp", 930.0)),
            "flowrate_per_well_hot": hot_flow,
            "flowrate_per_well_cld": cold_flow,
            "well_spacing": float(props.get("well_spacing", 60.0)),
            "cost_per_m": float(props.get("cost_per_m", 500.0)),
            "Thot": float(props.get("Thot", 250.0)),
            "Tcld": float(props.get("Tcld", Tinit)),
            "max_charge_rate": float(Qmax),
            "fluid": str(fluid),
            "mode": "continuous",
            "nY": int(nY),
        }

        self.utes = UTES(**definitions)
        self.nY = int(nY)
        self.recovery = float(recovery)
        self.Tinit = float(Tinit)
        self.Qmax = float(Qmax)
        self.mode = "continuous"
        self.reversible_wells = bool(reversible_wells)
        self.flowrate_per_well_prod = hot_flow
        self.flowrate_per_well_inj = cold_flow
        self.rho = float(definitions["rho_s"])
        self.cp = float(definitions["cs"])
        self.void = float(definitions["porosity"])
        self.depth = float(definitions["depth"])
        self.thickness = float(definitions["thickness"])
        self.well_mdot_multiplier = float(
            props.get("well_mdot_multiplier", 1_000_000.0)
        )
        self.well_count_rounding = str(
            props.get("well_count_rounding", "ceil")
        ).lower()
        self.well_pattern_enabled = False
        self.well_pattern_prod = 0
        self.well_pattern_inj_per_prod = 0

        pipe_config = {
            "length": definitions["depth"],
            "diameter": 0.25,
            "roughness": 1.5e-6,
            "cost_per_m": 200.0,
        }
        self.utes.hotWell = Pipes(**pipe_config)
        self.utes.cldWell = Pipes(**pipe_config)
        self.utes.subsurfacePump = Pump(
            efficiency=0.70,
            unit_cost=500.0,
        )

        self.utes.hotWell.fluids.name = "water"
        self.utes.hotWell.fluids.get_props(i=-1, T=self.utes.Thot, q=0)
        self.utes.cldWell.fluids.name = "water"
        self.utes.cldWell.fluids.get_props(
            i=-1,
            T=self.utes.Tcld,
            P=self.utes.hotWell.fluids.P0,
        )

        self.hotWell = self.utes.hotWell
        self.cldWell = self.utes.cldWell
        self.subsurfacePump = self.utes.subsurfacePump
        self.charge_prod_Nwell = 0
        self.charge_inj_Nwell = 0
        self.discharge_prod_Nwell = 0
        self.discharge_inj_Nwell = 0
        self.energy_capacity = 0.0
        self.mass = 0.0
        self.volume = 0.0
        self.side_length = 0.0
        self.net_energy = 0.0
        self.energy_in_tot = 0.0
        self.energy_out_tot = 0.0
        self.eff = 0.0

    @property
    def power(self):
        return self.utes.Q

    @power.setter
    def power(self, value):
        self.utes.Q = np.asarray(value, dtype=float)

    @property
    def energy(self):
        return self.utes.E

    @energy.setter
    def energy(self, value):
        self.utes.E = np.asarray(value, dtype=float)

    @property
    def Nwell_hot(self):
        return int(getattr(self.utes, "Nwell_hot", 0))

    @property
    def Nwell_cld(self):
        return int(getattr(self.utes, "Nwell_cld", 0))

    def geoTES_size(self):
        self.utes.calc_size()
        self.energy_capacity = self.utes.energy_capacity
        self.mass = self.utes.mass
        self.volume = self.utes.volume
        self.side_length = self.utes.side_length
        self.net_energy = self.utes.net_energy
        return self

    def geoTES_well_flows(self):
        self.utes.calc_well_flows()
        self.utes.calc_Nwell()

        final_year_power = self.utes.Q[-8760:]
        max_charge_power = float(np.max(final_year_power))
        max_discharge_power = float(-np.min(final_year_power))
        max_power = max(max_charge_power, max_discharge_power)
        enthalpy_difference = abs(
            self.hotWell.fluids.h0 - self.cldWell.fluids.h0
        )
        if max_power > 0.0 and enthalpy_difference > 0.0:
            design_mdot = (
                max_power
                * self.well_mdot_multiplier
                / enthalpy_difference
            )
            hot_divisor = float(
                np.ceil(self.utes.flowrate_per_well_hot)
            )
            cold_divisor = float(
                np.ceil(self.utes.flowrate_per_well_cld)
            )
            hot_ratio = design_mdot / hot_divisor
            cold_ratio = design_mdot / cold_divisor

            if self.well_count_rounding == "ceil":
                hot_well_count = int(np.ceil(hot_ratio))
                cold_well_count = int(np.ceil(cold_ratio))
            else:
                hot_well_count = int(hot_ratio)
                cold_well_count = int(cold_ratio)
        else:
            design_mdot = 0.0
            hot_well_count = 0
            cold_well_count = 0

        self.hotWell.fluids.mdot0 = design_mdot
        self.cldWell.fluids.mdot0 = design_mdot
        self.hotWell.fluids.mdot_to_vdot(-1)
        self.cldWell.fluids.mdot_to_vdot(-1)
        hourly_mdot = (
            np.abs(final_year_power)
            * self.well_mdot_multiplier
            / enthalpy_difference
            if enthalpy_difference > 0.0
            else np.zeros(8760, dtype=float)
        )
        self.utes.hotWell.fluids.mdot = hourly_mdot
        self.utes.cldWell.fluids.mdot = hourly_mdot
        self.hotWell.fluids.mdot = hourly_mdot
        self.cldWell.fluids.mdot = hourly_mdot

        self.utes.Nwell_hot = hot_well_count
        self.utes.Nwell_cld = cold_well_count
        self.utes.Nwell = max(hot_well_count, cold_well_count)
        self.charge_prod_Nwell = self.Nwell_hot
        self.charge_inj_Nwell = self.Nwell_cld
        self.discharge_prod_Nwell = self.Nwell_hot
        self.discharge_inj_Nwell = self.Nwell_cld
        return self

    def geoTES_annual_energy(self):
        self.utes.calc_annual_energy()
        self.energy_in_tot = self.utes.energy_in_tot
        self.energy_out_tot = self.utes.energy_out_tot
        self.eff = getattr(self.utes, "eff_check", 0.0)
        return self

    def calculate_subsurface_costs(
        self,
        exploration_cost,
        permitting_cost,
        flowline_length_m,
        piping_cost_usd_ft,
        m_to_ft,
        makeup_water_unit_cost,
        subsurface_water_loss,
        property_tax_rate,
    ):
        project_root = Path(__file__).resolve().parent
        subsurface_root = project_root / "Subsurface TEA Model"
        if subsurface_root.exists():
            sys.path.insert(0, str(subsurface_root))
        from DrillingCostUpdated import DrillingCostUpdated

        hot_drilling = DrillingCostUpdated(
            self.Nwell_hot,
            0,
            self.utes.depth,
            self.utes.thickness,
            "Small",
            1,
            1.5,
            "Deviated",
            "Liner",
        )
        hot_well_cost = hot_drilling.TotalDC(hot_drilling.WellCost())
        cold_drilling = DrillingCostUpdated(
            self.Nwell_cld,
            0,
            self.utes.depth,
            self.utes.thickness,
            "Small",
            1,
            1.5,
            "Deviated",
            "Liner",
        )
        cold_well_cost = cold_drilling.TotalDC(cold_drilling.WellCost())

        total_wells = self.Nwell_hot + self.Nwell_cld
        flowline_cost = (
            flowline_length_m
            * m_to_ft
            * piping_cost_usd_ft
            * total_wells
        )
        well_maintenance = 0.015 * (
            hot_well_cost + cold_well_cost + flowline_cost
        )
        makeup_water_cost = (
            makeup_water_unit_cost
            * self.Nwell_hot
            * (self.hotWell.fluids.mdot0 * 18.0917 * 34.2857 * 365.0)
            * subsurface_water_loss
        )

        self.hotWell.calculate_pressure_drop(
            np.float64(self.utes.flowrate_per_well_hot),
            np.float64(self.hotWell.fluids.rho0),
            np.float64(self.hotWell.fluids.mu0),
        )
        self.cldWell.calculate_pressure_drop(
            np.float64(self.utes.flowrate_per_well_cld),
            np.float64(self.cldWell.fluids.rho0),
            np.float64(self.cldWell.fluids.mu0),
        )

        rho_average = np.float64(
            0.5 * (self.hotWell.fluids.rho0 + self.cldWell.fluids.rho0)
        )
        self.utes.reservoir_dp0 = self.utes.res_dp(
            np.float64(self.utes.flowrate_per_well_hot),
            np.float64(rho_average),
        )
        self.subsurfacePump.dp0 = (
            self.hotWell.dp
            + self.cldWell.dp
            + self.utes.reservoir_dp0
        )
        self.subsurfacePump.fluids.mdot0 = self.utes.flowrate_per_well_hot
        self.subsurfacePump.W0 = self.subsurfacePump.calculate_pumping_power(
            np.asarray([self.subsurfacePump.fluids.mdot0], dtype=float),
            np.asarray([self.hotWell.fluids.rho0], dtype=float),
            np.asarray([self.subsurfacePump.dp0], dtype=float),
        )
        self.subsurfacePump.W0 = np.asarray(self.subsurfacePump.W0, dtype=float) * self.Nwell_hot
        self.subsurfacePump.calculate_pump_cost()

        allhours = np.ones(8760, dtype=bool)
        hot_temperature = np.full(8760, self.utes.Thot)
        cold_temperature = np.full(8760, self.utes.Tcld)
        self.hotWell.fluids.get_props(i=allhours, T=hot_temperature, q=np.full(8760, 0.0))
        self.cldWell.fluids.get_props(
            i=allhours,
            T=cold_temperature,
            P=np.full(8760, self.hotWell.fluids.P0),
        )

        if self.Nwell_hot <= 0 or self.Nwell_cld <= 0:
            self.subsurfacePump.W = np.zeros(8760 * self.nY, dtype=float)
            self.subsurfacePump.W0 = np.zeros(1, dtype=float)
            self.subsurfacePump.dp = np.zeros(8760 * self.nY, dtype=float)
            self.subsurfacePump.dp0 = 0.0
            self.subsurfacePump.totalCost = np.zeros(1, dtype=float)
            self.total_well_cost = hot_well_cost + cold_well_cost
            self.total_pump_cost = 0.0

            subsurface_capital = (
                exploration_cost
                + permitting_cost
                + hot_well_cost
                + cold_well_cost
                + flowline_cost
            )
            pump_maintenance = 0.0
            annual_tax_insurance = property_tax_rate * subsurface_capital
            subsurface_om = (
                well_maintenance
                + pump_maintenance
                + makeup_water_cost
                + annual_tax_insurance
            )
            final_year_power = self.utes.Q[-8760:]
            return {
                "hot_well_cost": hot_well_cost,
                "cold_well_cost": cold_well_cost,
                "flowline_cost": flowline_cost,
                "pump_cost": 0.0,
                "subsurface_capital": subsurface_capital,
                "subsurface_om": subsurface_om,
                "charge_pump_energy": 0.0,
                "discharge_pump_energy": 0.0,
                "charge_hours": int(np.count_nonzero(final_year_power > 0.0)),
                "discharge_hours": int(np.count_nonzero(final_year_power < 0.0)),
            }

        self.hotWell.calculate_pressure_drop(
            self.hotWell.fluids.mdot / self.Nwell_hot,
            self.hotWell.fluids.rho,
            self.hotWell.fluids.mu,
        )
        self.cldWell.calculate_pressure_drop(
            self.cldWell.fluids.mdot / self.Nwell_cld,
            self.cldWell.fluids.rho,
            self.cldWell.fluids.mu,
        )
        rho_average = 0.5 * (self.hotWell.fluids.rho + self.cldWell.fluids.rho)
        self.utes.reservoir_dp = self.utes.res_dp(
            self.hotWell.fluids.mdot / self.Nwell_hot,
            rho_average,
        )
        self.subsurfacePump.dp = (
            self.hotWell.dp
            + self.cldWell.dp
            + self.utes.reservoir_dp
        )
        self.subsurfacePump.fluids.mdot = (
            self.hotWell.fluids.mdot / self.Nwell_hot
        )
        self.subsurfacePump.W = self.subsurfacePump.calculate_pumping_power(
            self.subsurfacePump.fluids.mdot,
            self.hotWell.fluids.rho,
            self.subsurfacePump.dp,
        )
        self.subsurfacePump.W = self.subsurfacePump.W * self.Nwell_hot

        subsurface_capital = (
            exploration_cost
            + permitting_cost
            + hot_well_cost
            + cold_well_cost
            + float(np.asarray(self.subsurfacePump.totalCost).ravel()[0])
            + flowline_cost
        )
        pump_maintenance = 0.05 * float(
            np.asarray(self.subsurfacePump.totalCost).ravel()[0]
        )
        annual_tax_insurance = property_tax_rate * subsurface_capital
        subsurface_om = (
            well_maintenance
            + pump_maintenance
            + makeup_water_cost
            + annual_tax_insurance
        )

        final_year_power = self.utes.Q[-8760:]
        charge_mask = final_year_power > 0.0
        discharge_mask = final_year_power < 0.0
        charge_pump_energy = float(np.sum(self.subsurfacePump.W[charge_mask]))
        discharge_pump_energy = float(np.sum(self.subsurfacePump.W[discharge_mask]))

        self.total_well_cost = hot_well_cost + cold_well_cost
        self.total_pump_cost = float(
            np.asarray(self.subsurfacePump.totalCost).ravel()[0]
        )

        return {
            "hot_well_cost": hot_well_cost,
            "cold_well_cost": cold_well_cost,
            "flowline_cost": flowline_cost,
            "pump_cost": self.total_pump_cost,
            "subsurface_capital": subsurface_capital,
            "subsurface_om": subsurface_om,
            "charge_pump_energy": charge_pump_energy,
            "discharge_pump_energy": discharge_pump_energy,
            "charge_hours": int(np.count_nonzero(charge_mask)),
            "discharge_hours": int(np.count_nonzero(discharge_mask)),
        }
