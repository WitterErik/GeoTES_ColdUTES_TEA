"""Construct and initialize the model's major component objects."""
from pathlib import Path
import sys
from types import SimpleNamespace

import CSP_GeoTES_user_inputs as user_inputs
import initialization

from economics_class_update import economics_class
from fluid_class_update import calc_fluid_props
from geoTES_class_update import geoTES_class
from solar_class_update import solar_class
from thermo_cycle_class_update import thermo_cycle_class
#from utes_adapter import UTESAdapter

# Add in Cold UTES Code
# Resolve the path to the 'Cold UTES' directory
# This is temporary: but in the meantime each user will have to 
# manually specify the path from this directory to the one that contains
# the Cold-UTES code
# For JDM
target_dir = Path(__file__).resolve().parents[3] / "FY25_Data_Center_Cooling/FY25_DMA_Initiative_Cold_UTES/TEA Codes/"

# For RB
#target_dir = Path(__file__).resolve().parents[2] / "FY25_DMA_Initiative_Cold_UTES" / "TEA Codes"

sys.path.insert(0, str(target_dir))

# Now import the file normally (without .py)
from components.UTES_class import UTES
from components.piping_class import Pipes
from components.pumping_class import Pump
from components.fluid_stream import FluidStream



def initialize_plant():
    """Build component classes and initialize all four GeoTES fluid boundaries."""
    location = user_inputs.system["location"]
    n_years = int(user_inputs.system["nY"])

    csp_specs = dict(user_inputs.csp_specs)
    ltpc_design = dict(user_inputs.ltpc_design)
    settings = dict(user_inputs.GeoTES_definitions)

    scenario_name = str(user_inputs.system.get("plant_scenario", "baseline")).lower()
    if scenario_name != "baseline":
        if scenario_name not in user_inputs.plant_scenarios:
            raise ValueError(
                f"Unknown plant_scenario '{scenario_name}'. "
                f"Choose: baseline, {', '.join(user_inputs.plant_scenarios)}"
            )
        scenario = user_inputs.plant_scenarios[scenario_name]
        ltpc_design["Wout"] = float(scenario["power_mw_e"])
        settings["Qmax"] = float(scenario["Qmax"])
        if "flowrate_per_well_hot" in scenario:
            user_inputs.GeoTES_definitions["flowrate_per_well_hot"] = float(scenario["flowrate_per_well_hot"])
        if "flowrate_per_well_cld" in scenario:
            user_inputs.GeoTES_definitions["flowrate_per_well_cld"] = float(scenario["flowrate_per_well_cld"])
        if "fix_well_ratio" in scenario:
            user_inputs.GeoTES_definitions["fix_well_ratio"] = float(scenario["fix_well_ratio"])
        if "solar_multiple" in scenario:
            csp_specs["solar_multiple"] = float(scenario["solar_multiple"])

    csp = solar_class(
        location,
        csp_specs["mirror_type"],
        csp_specs["nominal_dni"],
        csp_specs["solar_multiple"],
        csp_specs["initial_size"],
        csp_specs["csp_tmax"],
        csp_specs["csp_tmin"],
        csp_specs["csp_land_mult"],
        user_inputs.csp_costs,
        n_years,
        mirror_aperture_source=csp_specs["mirror_aperture_source"],
        land_area_source=csp_specs["land_area_source"],
        aperture_width=csp_specs["aperture_width"],
        aperture_length=csp_specs["aperture_length"],
        number_of_arrays=csp_specs["number_of_arrays"],
        mirror_aperture=csp_specs["mirror_aperture"],
        land_area=csp_specs["land_area"],
    )

    ltpc_design["jdm_cost_mode"] = (
        str(user_inputs.system.get("dispatch_profile", "thermal_load")).lower() == "jdm"
    )
    power_cycle = thermo_cycle_class(
        user_inputs.ltpc_type,
        ltpc_design,
        str(user_inputs.ltpc_foff),
        user_inputs.ltpc_costs,
        n_years,
    )
    
    # Create UTES class
    geotes = UTES(**user_inputs.GeoTES_definitions)
    geotes.hotWell = Pipes(**user_inputs.UTES_pipe)
    geotes.cldWell = Pipes(**user_inputs.UTES_pipe)
    
    geotes.subsurfacePump = Pump(**user_inputs.GeoTES_pump)
   
    geotes.hotWell.fluids = FluidStream(**user_inputs.GeoTES_fluid)
    geotes.cldWell.fluids = FluidStream(**user_inputs.GeoTES_fluid)
    
    geotes.hotWell.fluids.get_props(i=-1, T = geotes.Thot, q = 0)
    geotes.cldWell.fluids.get_props(i=-1, T = geotes.Tcld, P = geotes.hotWell.fluids.P0)
    
    
    '''
    if settings["mode"] == "continuous" and settings.get("backend", "updated") == "utes":
        geotes = UTESAdapter(
            settings["recovery"],
            settings["Tinit"],
            user_inputs.gtes_flowrate,
            settings["Qmax"],
            user_inputs.gtes_props,
            settings["fluid"],
            n_years,
            user_inputs.reversible_wells,
        )
    else:
        geotes = geoTES_class(
            settings["recovery"],
            settings["Tinit"],
            user_inputs.gtes_flowrate,
            settings["Qmax"],
            user_inputs.gtes_props,
            settings["fluid"],
            settings["mode"],
            n_years,
            user_inputs.gtes_well_pattern,
            user_inputs.reversible_wells,
        )

    (
        geotes.charge_production,
        geotes.charge_injection,
        geotes.discharge_production,
        geotes.discharge_injection,
    ) = initialization.initialize_gtes_states()
    
    geotes.charge_production = calc_fluid_props(geotes.charge_production, "pT")
    geotes.charge_injection = calc_fluid_props(geotes.charge_injection, "pT")
    geotes.discharge_production = calc_fluid_props(geotes.discharge_production, "qT")
    geotes.discharge_injection = calc_fluid_props(geotes.discharge_injection, "pT")
    '''
    economics = economics_class(user_inputs.finance)

    return SimpleNamespace(
        location=location,
        n_years=n_years,
        total_hours=n_years * 8760,
        csp=csp,
        power_cycle=power_cycle,
        geotes=geotes,
        economics=economics,
    )
