# user inputs file

from pathlib import Path

base_dir = Path(__file__).resolve().parent
subsurface_dir = base_dir / "Subsurface TEA Model"
utility_dir = base_dir / "utility"
SAM_dir = base_dir / "SAM"
data_dir = base_dir / "data"

output_dir = base_dir / "Outputs"
utes_package_root = base_dir.parent.parent / "FY25_DMA_Initiative_Cold_UTES" / "TEA Codes"

# ==========================================
# system and simulation parameters
# ==========================================
system = {
    "location": "Antelope Hills CA",
    "nY": 1, #2,                 # number of years to run simulation
    "save_figs": True,      # true to save plots
    "dispatch_profile": "jdm",  # "jdm" replicates the JDM script; "thermal_load" uses qload dispatch
    "plant_scenario": "original",  # "original", "demonstration", or "commercial"
}

# MainCode plant scenarios. Commercial is 45 MW-e total; it is not 45 MW-e added
# to the demonstration. CSP field sizing remains in csp_specs below: SAM sizing uses
# solar_multiple, while explicit sizing uses mirror_aperture_source="user".
plant_scenarios = {
    "original": {
        "power_mw_e": 199.0,
        "Qmax": 920.63,
    },
    "demonstration": {
        "power_mw_e": 0.1,
        "Qmax": 920.63 * 0.1 / 199.0,
    },
    "commercial": {
        "power_mw_e": 45.0,
        "Qmax": 920.63 * 45.0 / 199.0,
    },
}

# ==========================================
# operating hours and seasons
# ==========================================
#  month-day definitions (non-leap year)
jan, feb, mar, apr, may, jun, jul, aug, sep, oct, nov, dec = 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31

# Seasonal simulation phases use MATLAB's 1-based hour-of-year boundaries.
phases = {
    "phase1": [1, (jan + feb + mar) * 24 + 1],
    "phase2": [(jan + feb + mar) * 24 + 1,
               (jan + feb + mar + apr + may + jun + jul + aug + sep) * 24 + 1],
    "phase3": [
        ((jan + feb + mar + apr + may + jun + jul + aug + sep) * 24 + 1),
        (jan + feb + mar + apr + may + jun + jul + aug + sep + oct + nov + dec) * 24 + 1
    ]
}

# daily operating hours of interest
operating_hours = {
    "op_hour1": list(range(17, 23)),#list(range(17, 25)),
    "op_hour2": list(range(17, 23)), #list(range(17, 24)),
    "op_hour3": list(range(17, 23)) #list(range(17, 24))
}

# ==========================================
#### CSP inputs
# ==========================================
csp_specs = {
    "mirror_type": "Parabolic trough",
    "nominal_dni": 950,          # Nominal Direct Normal Irradiance, W/m2
    "solar_multiple": 1.75, #2.5,
    "initial_size": 100,
    "csp_tmax": 250,             # Max temperature, C
    "csp_tmin": 100,             # Min temperature, C
    "csp_land_mult": 1.1,
    "mirror_aperture_source": "sam",  # "sam" or "user"
    "land_area_source": "sam",        # "sam" or "user"
    "aperture_width": 8.2,             # m, used in user mirror calculation
    "aperture_length": 21.0,           # m, used in user mirror calculation
    "number_of_arrays": 24,
    "mirror_aperture": 0.0,            # m2, single-array override; 0 calculates as width x length
    "land_area": 0.0,                  # m2, total user override; 0 calculates as mirror area x array count
}

# Cost sub-dictionary
csp_costs = {
    "solar_field": 105,                 # Mirror cost, structures, drives, pylons, $/m2
    "land": 20,                         # Site improvements, $/m2
    "foundations": 0, #130,                 # Land and foundations & wind fence, $/m2
    "balance_of_field": 0, #38,             # electrical instrumentation, controls, installation, $/m2
    "indirect_costs": 0, #80,               # construction-related, QA/QC, commissioning, travel etc.
    "fixed_costs": 0, #640000,             # assembly, tooling, etc., $
    "HX": 250                           # Heat exchanger to high-temp TES, $/kWh-th

}

# ==========================================
# Low-Temperature Power Cycle (LTPC) Settings
# ==========================================
ltpc_type = "HE"  # Type of power cycle [heat engine]

ltpc_design = {
    "Wout": 199,    # Power output, MW-e
    "T0": 25,       # Design ambient temperature, C
    "TIT": 250,     # Turbine inlet temperature, C (Eff/Qin calculated from this)
    "fan": 0.1
}

# Use PATHLIB to safely resolve the excel file location 
ltpc_foff = data_dir / "example_off_design.xlsx" 

ltpc_costs = {
    "power_block": 750,  # power block, $/kW-e
    "HX": 250,           # heat exchanger between TES and power block, $/kWh-th
}

# ==========================================
# Low temp GeoTES inputs
# ==========================================
reversible_wells = False        # Are charge production wells used as discharge injection wells (and charge injection wells used as discharge production wells)

gtes_well_pattern = {
    "enabled": False,          # False uses original direct well sizing
    "production": 1,           # 1 or 2 production wells per pattern
    "injection_per_production": 6,
}

gtes_settings = {
    "recovery" : 0.9, #0.95 ,           # Fraction of input thermal energy that is recovered
    "Tinit" : 50,                 # Initial reservoir temperature, C
    "Qmax" : 920.63 , #+ 3 * 200,    # Maximum charging power input, MWh-th
    "fluid" : 'water',            # type of fluid
    "mode": "continuous",         # separate, continuous, or push-pull
    "backend": "utes"             # "utes" or "updated"
}

qload = 0.0  # JDM parity mode does not use a separate thermal load

# define the production and injection flow rates in L/s
gtes_flowrate = {
    "production" : 80,
    "injection" : 40
}

gtes_props = {
    "rho": 2350, #2000,           # Rock density, kg/m3
    "cp": 930, #800,             # Rock heat capacity, J/kg.K
    "void": 0.32,          # Porosity
    "depth": 500,          # Well depth, m
    "thickness": 150,      # Production thickness, m
    "permeability": 5e-11,
    "well_spacing": 60,
    "width": 500,
    "length": 160,
    "Thot": 250,
    "Tcld": 50,
    # MainCode uses MW-to-W; the current external UTES method used by JDM uses 1,000.
    # This changes the calculated flow, well counts, and associated subsurface costs.
    "well_mdot_multiplier": 1_000_000.0,
    "well_count_rounding": "trunc",
}


# ==========================================
# Financial and economic inputs
# ==========================================
# ==========================================
finance = {
    "lifetime": 50,        # Lifetime in years
    "elec_price": 0.05,    # Electricity price - dollars per kWhe.
    "inflation": 0.025,    # Inflation
    "irr": 0.10,           # Internal Rate of Return
    "debt_frac": 0.60,     # Project debt fraction
    "debt_ir": 0.08,       # Debt interest rate
    "tax_rate": 0.28,      # Tax rate
    "deprec": [0.20, 0.32, 0.20, 0.14, 0.14],  # Depreciation array
    "annual_cost": [1.0, 0.0, 0.0],            # Capital cost incurred in which years
    "construc_ir": 0.0,    # Construction interest rate
    "onm": 0.015,          # Operations & maintenance fraction of total capital cost
    "itc": 0.4             # Investment tax credit
}

# ============================================
# Wellfield, Exploration, and Piping Constants
# ============================================
exploration_specs = {
    "field_type": "Greenfield",
    "wells_count": 3,
    "target_depth": 20000,
    "cost_multiplier": 1.2
}

engineering = {
    "flowline_length_m": 300,      # pipe meters per well
    "piping_cost_usd_ft": 256.98,  # Piping unit cost
    "m_to_ft": 3.28084,            # Unit conversion factor
    "ppi_multiplier": 1.175,       # Legal/permitting inflation scaling
    "base_permitting_cost": 1000000 # GETEM base permitting cost ($)
}

# ==========================================
# Financial / Economic Inputs
# ==========================================
finance = {
    "lifetime": 50,
    "elec_price": 0.05,
    "inflation": 0.025,
    "irr": 0.10,
    "debt_frac": 0.60,
    "debt_ir": 0.08,
    "tax_rate": 0.28,
    "deprec": [0.20, 0.32, 0.20, 0.14, 0.14],
    "annual_cost": [1.0, 0.0, 0.0],
    "construc_ir": 0.0,
    "onm_rate": 0.015,
    "itc_rate": 0.4,
    "property_tax_rate": 0.0075,
}

# LCOH Baselines / Comparison offsets
finance_baseline_offsets = {
    "lcoh_csp_offset": 923.49e6,
    "lcoh_om_offset": 13.85e6,
    "lcoh_sub_cap_offset": 95.42e6,
    "lcoh_sub_om_offset": 2.80e6,
    "lcoh_ein_offset": 62.5886,
}
