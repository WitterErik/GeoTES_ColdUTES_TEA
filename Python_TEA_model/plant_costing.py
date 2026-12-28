"""GeoTES wellfield costing and levelized-cost calculations."""

import numpy as np
from types import SimpleNamespace

import CSP_GeoTES_user_inputs as user_inputs
import initialization

initialization.setup_environmental_paths()

from DrillingCostUpdated import DrillingCostUpdated
from ExplorationCost import ExplorationCost
from InjectionPumpingCost import InjectionPumpingCost
from ProductionPumpingCost import ProductionPumpingCost
#from utes_adapter import UTESAdapter


def _production_pump(geotes, flowrate, rho, n_wells):
    """Return production-pump estimator, duty/cost tuple, and maintenance cost."""
    flowrate = flowrate * rho / 1000.0
    
    # Calculate productivity index
    PI = (flowrate * 7936.6416) / (geotes.reservoir_dp0 * 0.00014504)   # convert SI units to lb/hr-psi
    pump = ProductionPumpingCost(
        geotes.Tcld, flowrate, n_wells, PI, geotes.depth,
        geotes.thickness, "Small", "Lineshaft", "Liner", 1.553,
    )
    prod_head = pump.head_prod_top()
    suction_depth = pump.suction_depth(pump.head_suction(prod_head))
    power = pump.pump_power(
        suction_depth, pump.casing_friction(suction_depth, prod_head)
    )
    cost = pump.pump_cost(power, suction_depth)
    duty_cost = pump.total_pump_duty_cost(power, cost)
    maintenance = pump.pump_maintenance_cost(suction_depth, cost)
    return pump, flowrate, duty_cost, maintenance


def _injection_pump(geotes, state, production_flowrate, injection_temperature, mode):
    """Return injection-pump estimator and duty/cost tuple."""
    injection_flowrate = geotes.flowrate_per_well_inj * state.rho / 1000.0
    pressure_source = state.p * 14.5038
    pump = InjectionPumpingCost(
        geotes.Tinit, injection_temperature, injection_flowrate,
        production_flowrate, pressure_source,
        geotes.discharge_inj_Nwell if mode == "Discharge" else geotes.charge_inj_Nwell,
        7645, geotes.depth, geotes.thickness, "Small", "Openhole", 1.533, mode,
    )
    pump_power = pump.pump_power(pump.head_injection(pump.head_suction()))
    pump_cost = pump.pump_cost(pump_power)
    return pump, pump.total_pump_duty_cost(pump_power, pump_cost)

def evaluate_energy_balances(plant, qload_hourly):
    """Calculate annual metrics and return costs and reporting values."""
    csp = plant.csp
    LTPC = plant.power_cycle
    geotes = plant.geotes
    nY = plant.n_years
    plant.qload = (
        0.0
        if str(user_inputs.system.get("dispatch_profile", "thermal_load")).lower() == "jdm"
        else float(user_inputs.qload)
    )

    print("📈 Processing annual energy balances...")
    geotes.calc_size()
    geotes.calc_well_flows()
    geotes.calc_Nwell()
    geotes.calc_annual_energy()
    
    csp.CSP_annual_energy()
    LTPC.PC_annual_energy()
        
    print("📈 Calculate subsurface pump power consumption...")
    # Calculate design point pressure loss and pump power 
    
    # Reservoir pressure drop
    rho_ave = np.float64(0.5 * (geotes.hotWell.fluids.rho0 + geotes.cldWell.fluids.rho0))
    geotes.reservoir_dp0 = geotes.res_dp( np.float64(geotes.flowrate_per_well_hot) , np.float64(rho_ave))
    
    # Can use a GETEM approach or a custom approach
    if geotes.subsurfacePump.cost_mode == "GETEM":
        # This function also calculates pump cost and maintenance so that can be skipped later
        _, _, charge_prod_duty, geotes.pump_maintenance = _production_pump(
            geotes, geotes.flowrate_per_well_hot, geotes.hotWell.fluids.rho0, geotes.Nwell_hot
            )
        
        geotes.subsurfacePump.W0 = charge_prod_duty[0] * 1e3 # Convert from kW to W
        geotes.subsurfacePump.totalCost = charge_prod_duty[1] # Capital cost
         
        
    else:
    
        # Hot well pressure drop
        geotes.hotWell.calculate_pressure_drop(np.float64(geotes.flowrate_per_well_hot),
                                                          np.float64(geotes.hotWell.fluids.rho0),
                                                          np.float64(geotes.hotWell.fluids.mu0))
        
        # Cold well pressure drop
        geotes.cldWell.calculate_pressure_drop(np.float64(geotes.flowrate_per_well_cld) ,
                                               np.float64(geotes.cldWell.fluids.rho0) ,
                                               np.float64(geotes.cldWell.fluids.mu0))
        
        # Total pressure drop
        geotes.subsurfacePump.dp0 = (geotes.hotWell.dp + geotes.cldWell.dp + geotes.reservoir_dp0)
        # Also have to overcome density difference
        geotes.subsurfacePump.dp0 += (geotes.cldWell.fluids.rho0 - geotes.hotWell.fluids.rho0) * 9.81 * geotes.depth
        
        # calculate the pumping power & pump cost
        geotes.subsurfacePump.fluids.mdot0 = geotes.flowrate_per_well_hot
        geotes.subsurfacePump.W0 = geotes.subsurfacePump.calculate_pumping_power(np.float64(geotes.subsurfacePump.fluids.mdot0) , 
                                                                                 np.float64(geotes.hotWell.fluids.rho0), 
                                                                             geotes.subsurfacePump.dp0)
    
        # Total pump power
        geotes.subsurfacePump.W0 = geotes.subsurfacePump.W0[0] * geotes.Nwell_hot # in W
        
        
    # Calculate well fluid properties at every hour of the year
    allhours = np.ones(nY*8760,dtype=bool)
    geotes.hotWell.fluids.get_props(i=allhours, T = np.full(nY*8760,geotes.Thot), q = np.full(nY*8760,0))
    geotes.cldWell.fluids.get_props(i=allhours, T = np.full(nY*8760,geotes.Tcld), P = np.full(nY*8760,geotes.hotWell.fluids.P0))
    
    
    # Calculate the pump power for every hour of the year
    
    # Can use a GETEM approach or a custom approach
    if geotes.subsurfacePump.cost_mode == "GETEM":
        # For GETEM assume pump power varies with the cube of mass flow
        # because these functions are not set up to take arrays currently
        mdot_hourly = geotes.hotWell.fluids.mdot/geotes.Nwell_hot
        
        geotes.subsurfacePump.W = geotes.subsurfacePump.W0 * (mdot_hourly / geotes.flowrate_per_well_hot)**3
    
    else:
        # Hot well pressure drop at every hour
        geotes.hotWell.calculate_pressure_drop(geotes.hotWell.fluids.mdot/geotes.Nwell_hot,
                                                          geotes.hotWell.fluids.rho,
                                                          geotes.hotWell.fluids.mu)
        
        # Cold well pressure drop at every hour
        geotes.cldWell.calculate_pressure_drop(geotes.cldWell.fluids.mdot/geotes.Nwell_cld ,
                                               geotes.cldWell.fluids.rho ,
                                               geotes.cldWell.fluids.mu)
        
        # Total pressure drop at every hour
        rho_ave = 0.5 * (geotes.hotWell.fluids.rho + geotes.cldWell.fluids.rho)
        geotes.reservoir_dp = geotes.res_dp( geotes.hotWell.fluids.mdot/geotes.Nwell_hot , rho_ave)
        geotes.subsurfacePump.dp = (geotes.hotWell.dp + geotes.cldWell.dp + geotes.reservoir_dp)
        geotes.subsurfacePump.dp += (geotes.cldWell.fluids.rho - geotes.hotWell.fluids.rho) * 9.81 * geotes.depth
        
        # Pump power at every hour
        geotes.subsurfacePump.fluids.mdot = geotes.hotWell.fluids.mdot/geotes.Nwell_hot # Mass flow rates for each hour
        geotes.subsurfacePump.W = geotes.subsurfacePump.calculate_pumping_power(geotes.subsurfacePump.fluids.mdot , 
                                                                                 geotes.hotWell.fluids.rho, 
                                                                                 geotes.subsurfacePump.dp)
        
        geotes.subsurfacePump.W = geotes.subsurfacePump.W * geotes.Nwell_hot # W
        
    # Now find the number of charging hours and the total energy consumed by the pumps
    # Take final year
    Ql = geotes.Q[-8760:]
    Wl = geotes.subsurfacePump.W[-8760:] /1e6 # in MW
    
    geotes.charging_hours = int(np.count_nonzero(Ql > 0.0))
    geotes.discharging_hours = int(np.count_nonzero(Ql < 0.0))

    geotes.subsurfacePump.Wtot_charge = np.sum(Wl[Ql>0])
    geotes.subsurfacePump.Wtot_discharge = np.sum(Wl[Ql<0])
    geotes.subsurfacePump.Wtot = np.sum(Wl)
    
    # Total energy consumed by power cycle air cooler fan
    LTPC.fan_tot = geotes.discharging_hours * LTPC.fan0 * LTPC.Wout0 / 1e3
    
    # Calculate total energy terms
    geotes.max_hours = geotes.energy_capacity * 1000.0 / (LTPC.Wout0 / LTPC.eff0)
    plant.max_elec = (LTPC.Wout0 - geotes.subsurfacePump.W0/1e6
        - LTPC.fan0 * LTPC.Wout0) * geotes.max_hours / 1e3

    plant.capacity_hours = geotes.net_energy * 1000.0 / (LTPC.Wout0 / LTPC.eff0)
    plant.capacity_elec = (LTPC.Wout0 - geotes.subsurfacePump.W0/1e6
        - LTPC.fan0 * LTPC.Wout0) * plant.capacity_hours / 1e3

    # Calculate capacity factor
    plant.net_elec = LTPC.Wout_tot - geotes.subsurfacePump.Wtot_discharge/1e3 - LTPC.fan_tot
    plant.capacity_factor = 100.0 * 1000.0 * plant.net_elec / (
        LTPC.Wout0 - geotes.subsurfacePump.W0 / 1e6 - LTPC.fan0 * LTPC.Wout0
    ) / 8760.0
    
    return
    



def calculate_costs(plant, qload_hourly):
    """Calculate annual metrics and return costs and reporting values."""
    csp = plant.csp
    LTPC = plant.power_cycle
    geotes = plant.geotes
    econ = plant.economics
    
    csp.calc_CSP_cost(LTPC)
    LTPC.calc_PC_cost()
    
    print("🏗️  Calculating subsurface exploration, drilling, and capital structures...")
    exploration = user_inputs.exploration_specs
    geotes.total_exploration_cost = ExplorationCost(
        exploration["field_type"], exploration["wells_count"],
        exploration["target_depth"], exploration["cost_multiplier"],
    ).exploration_cost_calc()
    geotes.field_permitting = user_inputs.engineering["base_permitting_cost"] * user_inputs.engineering["ppi_multiplier"]

    
    # Updated code: no longer have option for reversible or separate wells
    # There is a hot well and a cold well. Can be operated in push-pull or continuous mode
    # There will be a pump on the surface to overcome the pressure drops
    
    # Drilling costs, maintenance costs and make-up water are calculated via GETEM
    # Pump power consumption is calculated via our own method
    # Pump cost and maintenance is calculated via GETEM
    
    if geotes.cost_mode == 'GETEM':
    
        # Hot well drilling cost
        hot_drilling_cost = DrillingCostUpdated(
            geotes.Nwell_hot,
            0,
            geotes.depth,
            geotes.thickness,
            "Small",
            1,
            1.5,
            "Deviated",
            "Liner",
        )
        
        a = hot_drilling_cost.WellCost()
        geotes.hotWell.drilling_cost = hot_drilling_cost.TotalDC(a)
    
        # Cold well drilling cost
        cld_drilling_cost = DrillingCostUpdated(
            geotes.Nwell_cld,
            0,
            geotes.depth,
            geotes.thickness,
            "Small",
            1,
            1.5,
            "Deviated",
            "Liner",
        )
        
        b = cld_drilling_cost.WellCost()
        geotes.cldWell.drilling_cost = cld_drilling_cost.TotalDC(b)
    
    elif geotes.cost_mode == 'cost_per_well':
        geotes.hotWell.drilling_cost = geotes.hotWell.cost_per_well_hot * geotes.Nwell_hot
        geotes.cldWell.drilling_cost = geotes.cldWell.cost_per_well_cld * geotes.Nwell_cld
    elif geotes.cost_mode == 'cost_per_m':
        geotes.hotWell.drilling_cost = geotes.hotWell.cost_per_well * geotes.Nwell_hot * geotes.hotWell.depth
        geotes.cldWell.drilling_cost = geotes.cldWell.cost_per_well * geotes.Nwell_cld * geotes.cldWell.depth
    
    # Total well cost
    geotes.total_well_cost = geotes.hotWell.drilling_cost + geotes.cldWell.drilling_cost
    
    # Pump cost
    if geotes.flow_control == 'push-pull':
        geotes.subsurfacePump.Npump = geotes.Nwell_hot + geotes.Nwell_cld
    if geotes.flow_control == 'continuous':
        geotes.subsurfacePump.Npump = geotes.Nwell_hot
        
    # If GETEM methods are used to calculate pump costs, then these have been calculated already so skip calculation routines
    if geotes.subsurfacePump.cost_mode != "GETEM":
        geotes.subsurfacePump.calculate_pump_cost()
    geotes.total_pump_cost = geotes.subsurfacePump.totalCost

    # Flowline cost    
    eng = user_inputs.engineering
    geotes.Charge_FlowLineCost = eng['flowline_length_m'] * 3.28084 * eng['piping_cost_usd_ft'] * (geotes.Nwell_hot + geotes.Nwell_cld)

    # Total subsurface capital cost
    geotes.total_UTES_cost = (
        geotes.total_exploration_cost
        + geotes.field_permitting
        + geotes.hotWell.drilling_cost
        + geotes.cldWell.drilling_cost
        + geotes.total_pump_cost
        + geotes.Charge_FlowLineCost
    )
    
    
    # Maintenance costs
    geotes.well_field_maintenance = 0.015 * (
        geotes.hotWell.drilling_cost
        + geotes.cldWell.drilling_cost
        + geotes.Charge_FlowLineCost
    )

    # Make up water cost
    SubsurfaceWaterLoss = eng["oil_saturation"] + eng["subsurface_water_loss_base"]
    geotes.makeup_water_cost = (
        eng["makeup_water_unit_cost"]
        * geotes.Nwell_hot
        * (geotes.hotWell.fluids.mdot0 * 18.0917 * 34.2857 * 365.0)
        * SubsurfaceWaterLoss
    )
    
    # Subsurface pump maintenance
    # If GETEM methods are used to calculate pump costs, then these have been calculated already so skip calculation routines
    if geotes.subsurfacePump.cost_mode != "GETEM":
        geotes.pump_maintenance = 0.05 * geotes.total_pump_cost 

    geotes.annual_tax_insurance = user_inputs.finance["property_tax_rate"] * geotes.total_UTES_cost

    geotes.total_UTES_OM = (
        geotes.well_field_maintenance
        + geotes.pump_maintenance
        + geotes.makeup_water_cost
        + geotes.annual_tax_insurance
    )


    econ.subsurface_capital_cost = geotes.total_UTES_cost
    econ.OnM_subsurface = geotes.total_UTES_OM

    econ.surface_capital_cost = csp.total_cost + LTPC.total_cost
    econ.OnM_surface = econ.OnM * econ.surface_capital_cost
    econ.Ein = geotes.subsurfacePump.Wtot_charge / 1e3 
    econ.Eout = LTPC.Wout_tot - geotes.subsurfacePump.Wtot_discharge / 1e3 - LTPC.fan_tot
    econ.calc_fcr()
    econ.calc_levelized_cost("E")
    
    econ.annual_capex = econ.total_capital_cost * econ.CRF
    econ.annual_total = (econ.total_capital_cost * econ.CRF + econ.OnM_total)
    
    econ.annual_capex_ITC = econ.total_capital_cost_ITC * econ.CRF
    econ.annual_total_ITC = (econ.total_capital_cost_ITC * econ.CRF + econ.OnM_total)

    # Arrays of capex and LCOE are useful for plotting
    Ccap = np.array(
        [
            geotes.total_exploration_cost,
            geotes.field_permitting,
            geotes.hotWell.drilling_cost,
            geotes.cldWell.drilling_cost,
            geotes.total_pump_cost, 
            geotes.Charge_FlowLineCost,
            csp.total_cost,
            LTPC.total_cost,
        ],
        dtype=float,
    )
    plant.Ccap = Ccap / 1e6
    plant.LCOE_dist = np.concatenate((Ccap * econ.FCR, [econ.OnM_subsurface, econ.OnM_surface])) / econ.Eout / 1e6
    
    # The LCOE that is attributable to geotes    
    geotes.LCOE = (
        np.sum(Ccap[:6]) * econ.FCR * 1e6 + econ.OnM_subsurface
    ) / (econ.Eout * geotes.energy_out_tot / LTPC.Qin_tot) / 1e6
    geotes.LCOE_ITC = (
        np.sum(Ccap[:6]) * econ.FCR * 1e6 * (1.0 - econ.ITC) + econ.OnM_subsurface
    ) / (econ.Eout * geotes.energy_out_tot / LTPC.Qin_tot) / 1e6
    
    # Create a dictionary to be written out of the main economic results
    econ.outputs = {
        "Total capital cost, M$" :econ.total_capital_cost / 1e6,
        "Annual capital cost, M$": econ.annual_capex / 1e6,
        "Total annual cost (inc. O&M), M$ ": econ.annual_total/1e6,
        "LCOE, $/kWh": econ.LCOE,
        "Total capital cost (inc. ITC), M$" :econ.total_capital_cost_ITC / 1e6,
        "Annual capital cost (inc. ITC), M$": econ.annual_capex_ITC / 1e6,
        "Total annual cost (inc. O&M) (inc. ITC), M$ ": econ.annual_total_ITC/1e6,
        "LCOE (inc. ITC), $/kWh": econ.LCOE_ITC, 
        "Exploration cost, M$":geotes.total_exploration_cost/1e6,
        "Permitting, M$":geotes.field_permitting/1e6,
        "Hot well drilling, M$":geotes.hotWell.drilling_cost/1e6,
        "Cold well drilling, M$":geotes.cldWell.drilling_cost/1e6,
        "Subsurface pumps, M$":geotes.total_pump_cost/1e6, 
        "Flow line, M$":geotes.Charge_FlowLineCost/1e6,
        "CSP, M$":csp.total_cost/1e6,
        "Low-temp. power cycle, M$":LTPC.total_cost/1e6,     
        "Exploration LCOE, $/kWh":geotes.total_exploration_cost * econ.FCR/ econ.Eout/1e6,
        "Permitting, LCOE, $/kWh":geotes.field_permitting* econ.FCR/ econ.Eout/1e6,
        "Hot well drilling, LCOE, $/kWh":geotes.hotWell.drilling_cost* econ.FCR/ econ.Eout/1e6,
        "Cold well drilling, LCOE, $/kWh":geotes.cldWell.drilling_cost* econ.FCR/ econ.Eout/1e6,
        "Subsurface pumps, LCOE, $/kWh":geotes.total_pump_cost* econ.FCR/ econ.Eout/1e6, 
        "Flow line, LCOE, $/kWh":geotes.Charge_FlowLineCost* econ.FCR/ econ.Eout/1e6,
        "CSP, LCOE, $/kWh":csp.total_cost* econ.FCR/ econ.Eout/1e6,
        "Low-temp. power cycle, LCOE, $/kWh":LTPC.total_cost* econ.FCR/ econ.Eout/1e6,
        "Subsurface O&M, $/kWh":econ.OnM_subsurface / econ.Eout / 1e6,
        "Surface O&M, $/kWh":econ.OnM_surface/ econ.Eout / 1e6,
        }

    
    return

    '''
    return SimpleNamespace(
        plant=plant,
        exploration_cost=total_exploration_cost,
        permitting_cost=field_permitting,
        hot_drill_cost=geotes.hotWell.drilling_cost,
        cld_drill_cost=geotes.cldWell.drilling_cost,
        pump_design_W=geotes.subsurfacePump.W0,
        charge_flowline=Charge_FlowLineCost,
        subsurface_capital=SubsurfaceCapitalCost,
        subsurface_om=SubsurfaceOandMCost,
        charging_hours=charging_hours,
        discharging_hours=discharging_hours,
        discharge_air_fan=discharge_air_fan,
        geotes_max_hours=geotes_max_hours,
        geotes_max_elec=geotes_max_elec,
        geotes_capacity_hours=geotes_capacity_hours,
        geotes_capacity_elec=geotes_capacity_elec,
        geotes_lcoe=econ.LCOE,
        geotes_lcoe_itc=econ.LCOE_ITC,
        net_electricity=net_elec,
        capacity_factor=capacity_factor,
        charge_pump_energy=Energy_charge_prod,
        discharge_pump_energy=Energy_discharge_prod,
        qload=qload,
    )
    '''
    '''
    zero_duty = (0.0, 0.0)
    utes_costs = None
    if isinstance(geotes, UTESAdapter):
        utes_costs = geotes.calculate_subsurface_costs(
            total_exploration_cost,
            field_permitting,
            initialization.FLOWLINE_LENGTH_M,
            initialization.PIPING_UNIT_COST_USD_FT,
            initialization.M_TO_FT,
            initialization.MAKEUP_WATER_UNIT_COST,
            initialization.OIL_SATURATION + initialization.SUBSURFACE_WATER_LOSS_BASE,
            initialization.PROPERTY_TAX_RATE,
        )
        charge_drill_prod_cost = utes_costs["hot_well_cost"]
        charge_drill_inj_cost = utes_costs["cold_well_cost"]
        charge_flowline_cost = utes_costs["flowline_cost"]
        discharge_drill_prod_cost = 0.0
        discharge_drill_inj_cost = 0.0
        discharge_flowline_cost = 0.0
        subsurface_capital_cost = utes_costs["subsurface_capital"]
        subsurface_om = utes_costs["subsurface_om"]
        design_pump_power_w = float(
            np.asarray(geotes.subsurfacePump.W0).ravel()[0]
        )
        charge_prod_duty = (
            design_pump_power_w / 1e3,
            utes_costs["pump_cost"],
        )
        charge_inj_duty = zero_duty
        discharge_prod_duty = (
            design_pump_power_w / 1e3,
            0.0,
        )
        discharge_inj_duty = zero_duty
    else:
        if geotes.mode == "separate":
            charge_prod_drill = DrillingCostUpdated(
                geotes.charge_prod_Nwell, 0, geotes.depth, geotes.thickness,
                "Small", 1, 1.5, "Deviated", "Liner",
            )
            charge_drill_prod_cost = charge_prod_drill.TotalDC(charge_prod_drill.WellCost())
            charge_inj_drill = DrillingCostUpdated(
                0, geotes.charge_inj_Nwell, geotes.depth, geotes.thickness,
                "Small", 1, 1.5, "Deviated", "Openhole",
            )
            charge_drill_inj_cost = charge_inj_drill.TotalDC(charge_inj_drill.WellCost())

            _, charge_prod_flow, charge_prod_duty, charge_prod_maintenance = _production_pump(
                geotes, geotes.charge_production, geotes.charge_prod_Nwell
            )
            _, charge_inj_duty = _injection_pump(
                geotes, geotes.charge_injection, charge_prod_flow,
                cycle.Tmax, "Charge",
            )
            charge_flowline_cost = (
                initialization.FLOWLINE_LENGTH_M * initialization.M_TO_FT
                * initialization.PIPING_UNIT_COST_USD_FT
                * (geotes.charge_prod_Nwell + geotes.charge_inj_Nwell)
            )
            charge_well_maintenance = 0.015 * (
                charge_drill_prod_cost + charge_drill_inj_cost + charge_flowline_cost
            )
            charge_makeup_water = (
                initialization.MAKEUP_WATER_UNIT_COST * geotes.charge_prod_Nwell
                * (charge_prod_flow * 18.0917 * 34.2857 * 365)
                * (initialization.OIL_SATURATION + initialization.SUBSURFACE_WATER_LOSS_BASE)
            )
        elif geotes.mode == "continuous":
            charge_drill_prod_cost = charge_drill_inj_cost = 0.0
            charge_prod_duty = charge_inj_duty = zero_duty
            charge_flowline_cost = charge_well_maintenance = 0.0
            charge_prod_maintenance = charge_makeup_water = 0.0
        else:
            raise ValueError(f"Unsupported GeoTES mode for costing: {geotes.mode}")

        discharge_prod_drill = DrillingCostUpdated(
            geotes.discharge_prod_Nwell, 0, geotes.depth, geotes.thickness,
            "Small", 1, 1.5, "Deviated", "Liner",
        )
        discharge_drill_prod_cost = (
            0.0 if user_inputs.reversible_wells
            else discharge_prod_drill.TotalDC(discharge_prod_drill.WellCost())
        )
        discharge_inj_drill = DrillingCostUpdated(
            0, geotes.discharge_inj_Nwell, geotes.depth, geotes.thickness,
            "Small", 1, 1.5, "Deviated", "Openhole",
        )
        discharge_drill_inj_cost = (
            0.0 if user_inputs.reversible_wells
            else discharge_inj_drill.TotalDC(discharge_inj_drill.WellCost())
        )

        _, discharge_prod_flow, discharge_prod_duty, discharge_prod_maintenance = _production_pump(
            geotes, geotes.discharge_production, geotes.discharge_prod_Nwell
        )
        _, discharge_inj_duty = _injection_pump(
            geotes, geotes.discharge_injection, discharge_prod_flow,
            geotes.Tinit, "Discharge",
        )
        if user_inputs.reversible_wells:
            discharge_inj_duty = zero_duty

        discharge_flowline_cost = (
            0.0 if user_inputs.reversible_wells
            else initialization.FLOWLINE_LENGTH_M * initialization.M_TO_FT
            * initialization.PIPING_UNIT_COST_USD_FT
            * (geotes.discharge_prod_Nwell + geotes.discharge_inj_Nwell)
        )
        discharge_well_maintenance = 0.015 * (
            discharge_drill_prod_cost + discharge_drill_inj_cost + discharge_flowline_cost
        )
        discharge_makeup_water = (
            initialization.MAKEUP_WATER_UNIT_COST * geotes.discharge_prod_Nwell
            * (discharge_prod_flow * 18.0917 * 34.2857 * 365)
            * (initialization.OIL_SATURATION + initialization.SUBSURFACE_WATER_LOSS_BASE)
        )

        subsurface_capital_cost = (
            total_exploration_cost + field_permitting
            + charge_drill_prod_cost + charge_drill_inj_cost
            + discharge_drill_prod_cost + discharge_drill_inj_cost
            + charge_prod_duty[1] + charge_inj_duty[1]
            + discharge_prod_duty[1] + discharge_inj_duty[1]
            + charge_flowline_cost + discharge_flowline_cost
        )
        annual_tax_insurance = initialization.PROPERTY_TAX_RATE * subsurface_capital_cost
        subsurface_om = (
            charge_well_maintenance + charge_prod_maintenance + charge_makeup_water
            + discharge_well_maintenance + discharge_prod_maintenance
            + discharge_makeup_water + annual_tax_insurance
        )

    
    print("💰 Calculating plant-level LCOE and capacity metrics...")
    year_start = (n_years - 1) * 8760
    year_end = n_years * 8760
    final_year_power = geotes.power[year_start:year_end]
    charging_hours = int(np.sum(final_year_power > 0))
    discharging_hours = int(np.sum(final_year_power < 0))
    discharge_air_fan = discharging_hours * cycle.fan0 * cycle.Wout0 / 1e3

    if utes_costs is not None:
        charging_hours = utes_costs["charge_hours"]
        discharging_hours = utes_costs["discharge_hours"]
        energy_charge_prod = utes_costs["charge_pump_energy"] / 1e6
        energy_charge_inj = 0.0
        energy_discharge_prod = utes_costs["discharge_pump_energy"] / 1e6
        energy_discharge_inj = 0.0
    elif geotes.mode == "separate":
        energy_charge_prod = charging_hours * charge_prod_duty[0] / 1e6
        energy_charge_inj = charging_hours * charge_inj_duty[0] / 1e6
        energy_discharge_prod = discharging_hours * discharge_prod_duty[0] / 1e6
        energy_discharge_inj = discharging_hours * discharge_inj_duty[0] / 1e6
    else:
        energy_charge_prod = charging_hours * discharge_prod_duty[0] / 1e6
        energy_charge_inj = charging_hours * discharge_inj_duty[0] / 1e6
        energy_discharge_prod = discharging_hours * discharge_prod_duty[0] / 1e6
        energy_discharge_inj = discharging_hours * discharge_inj_duty[0] / 1e6

    if utes_costs is not None:
        design_pump_power_w = float(
            np.asarray(geotes.subsurfacePump.W0).ravel()[0]
        )
        net_discharge_power = (
            cycle.Wout0
            - design_pump_power_w / 1e6
            - cycle.fan0 * cycle.Wout0
        )
    else:
        net_discharge_power = (
            cycle.Wout0 - discharge_prod_duty[0] / 1e3
            - discharge_inj_duty[0] / 1e3 - cycle.fan0 * cycle.Wout0
        )
    geotes_max_hours = geotes.energy_capacity * 1000 / (cycle.Wout0 / cycle.eff0)
    geotes_max_elec = net_discharge_power * geotes_max_hours / 1e3
    geotes_capacity_hours = geotes.net_energy * 1000 / (cycle.Wout0 / cycle.eff0)
    geotes_capacity_elec = net_discharge_power * geotes_capacity_hours / 1e3

    offsets = user_inputs.finance_baseline_offsets
    jdm_mode = (
        str(user_inputs.system.get("dispatch_profile", "thermal_load")).lower() == "jdm"
    )
    if jdm_mode:
        offsets = {
            "lcoh_csp_offset": 0.0,
            "lcoh_om_offset": 0.0,
            "lcoh_sub_cap_offset": 0.0,
            "lcoh_sub_om_offset": 0.0,
            "lcoh_ein_offset": 0.0,
        }
    econ.surface_capital_cost = (
        csp.total_cost + cycle.total_cost + 250 * qload * 1000
        - offsets["lcoh_csp_offset"]
    )
    econ.OnM_surface = (
        econ.OnM * (csp.total_cost + cycle.total_cost + 250 * qload * 1000)
        - offsets["lcoh_om_offset"]
    )
    econ.subsurface_capital_cost = subsurface_capital_cost - offsets["lcoh_sub_cap_offset"]
    econ.OnM_subsurface = subsurface_om - offsets["lcoh_sub_om_offset"]
    econ.Ein = (
        energy_charge_prod + energy_charge_inj + energy_discharge_prod
        + energy_discharge_inj - offsets["lcoh_ein_offset"]
    )
    if jdm_mode:
        econ.Qout = cycle.Qin_tot
    else:
        econ.Qout = float(np.sum(qload_hourly[year_start:year_end]) / 1e3)
    econ.calc_fcr()
    econ.calc_levelized_cost("H")

    econ.subsurface_capital_cost = subsurface_capital_cost
    econ.OnM_subsurface = subsurface_om
    econ.surface_capital_cost = csp.total_cost + cycle.total_cost
    econ.OnM_surface = econ.OnM * econ.surface_capital_cost
    econ.Ein = energy_charge_prod + energy_charge_inj
    econ.Eout = cycle.Wout_tot - energy_discharge_prod - energy_discharge_inj - discharge_air_fan
    econ.calc_fcr()
    econ.calc_levelized_cost("E")

    charge_pump_cost_for_array = (
        utes_costs["pump_cost"] if utes_costs is not None else charge_prod_duty[1]
    )
    capital_costs_millions = np.array([
        total_exploration_cost, field_permitting,
        charge_drill_prod_cost + charge_drill_inj_cost,
        charge_pump_cost_for_array, charge_inj_duty[1], charge_flowline_cost,
        discharge_drill_prod_cost + discharge_drill_inj_cost,
        discharge_prod_duty[1], discharge_inj_duty[1], discharge_flowline_cost,
        csp.total_cost, cycle.total_cost,
    ]) / 1e6
    geotes_capital = float(np.sum(capital_costs_millions[:10]))
    geotes_lcoe = (
        (geotes_capital * econ.FCR * 1e6 + econ.OnM_subsurface)
        / (econ.Eout * geotes.energy_out_tot / cycle.Qin_tot) / 1e6
    )
    geotes_lcoe_itc = (
        (geotes_capital * econ.FCR * 1e6 * (1 - econ.ITC) + econ.OnM_subsurface)
        / (econ.Eout * geotes.energy_out_tot / cycle.Qin_tot) / 1e6
    )
    net_electricity = econ.Eout
    capacity_factor = (
        100 * 1000 * net_electricity / net_discharge_power / 8760
    )

    if utes_costs is not None:
        charge_prod_duty = (
            design_pump_power_w / 1e3,
            utes_costs["pump_cost"],
        )
        charge_inj_duty = (0.0, 0.0)
        discharge_prod_duty = (
            design_pump_power_w / 1e3,
            0.0,
        )
        discharge_inj_duty = (0.0, 0.0)
        charge_flowline_cost = utes_costs["flowline_cost"]
        discharge_flowline_cost = 0.0

    charge_pump_energy_wh = (
        utes_costs["charge_pump_energy"]
        if utes_costs is not None
        else charging_hours * charge_prod_duty[0]
    )
    discharge_pump_energy_wh = (
        utes_costs["discharge_pump_energy"]
        if utes_costs is not None
        else discharging_hours * discharge_prod_duty[0]
    )

    '''
    