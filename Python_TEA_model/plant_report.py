"""Formatting and printing of annual CSP–GeoTES model results."""

from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

import user_inputs


def export_figures(results, qload_hourly, output_dir):
    """Save economic, storage, and dispatch figures for the completed run."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    plant = results.plant
    csp, cycle, geotes, econ = (
        plant.csp,
        plant.power_cycle,
        plant.geotes,
        plant.economics,
    )
    capital_costs = np.array([
        results.exploration_cost,
        results.permitting_cost,
        results.charge_drill_prod + results.charge_drill_inj,
        results.charge_prod_duty[1],
        results.charge_inj_duty[1],
        results.charge_flowline,
        results.discharge_drill_prod + results.discharge_drill_inj,
        results.discharge_prod_duty[1],
        results.discharge_inj_duty[1],
        results.discharge_flowline,
        csp.total_cost,
        cycle.total_cost,
    ]) / 1e6
    capital_labels = [
        "Exploration",
        "Permitting",
        "Charge drilling",
        "Charge production pumps",
        "Charge injection pump",
        "Charge flow line",
        "Discharge drilling",
        "Discharge production pumps",
        "Discharge injection pump",
        "Discharge flow line",
        "CSP",
        "Low-temp. power cycle",
    ]

    fig, ax = plt.subplots(figsize=(14, 6))
    ax.bar(np.arange(len(capital_costs)), capital_costs)
    ax.set_xticks(np.arange(len(capital_labels)))
    ax.set_xticklabels(capital_labels, rotation=45, ha="right")
    ax.set_ylabel("Capital cost, M$")
    ax.set_title("Capital cost breakdown")
    fig.tight_layout()
    fig.savefig(output_dir / "capital_cost.png", dpi=300)
    plt.close(fig)

    lcoe_contributions = np.concatenate((
        capital_costs * econ.FCR,
        np.array([econ.OnM_subsurface, econ.OnM_surface]) / 1e6,
    )) / econ.Eout
    lcoe_labels = capital_labels + ["Subsurface O&M", "Surface O&M"]
    fig, ax = plt.subplots(figsize=(14, 6))
    ax.bar(np.arange(len(lcoe_contributions)), lcoe_contributions)
    ax.set_xticks(np.arange(len(lcoe_labels)))
    ax.set_xticklabels(lcoe_labels, rotation=45, ha="right")
    ax.set_ylabel("LCOE, $/kWh-e")
    ax.set_title("LCOE contribution breakdown")
    fig.tight_layout()
    fig.savefig(output_dir / "LCOE.png", dpi=300)
    plt.close(fig)

    year_start, year_end = results.year_start, results.year_end
    year_hours = np.arange(year_end - year_start)
    fig, ax = plt.subplots(figsize=(14, 6))
    ax.plot(year_hours, geotes.energy[year_start:year_end] / 1000)
    ax.set_xlim(0, len(year_hours))
    ax.set_title("Energy in geoTES")
    ax.set_xlabel("Hour of the year")
    ax.set_ylabel("Energy in geoTES, GWh-th")
    fig.tight_layout()
    fig.savefig(output_dir / "geoTES_SOC.png", dpi=300)
    plt.close(fig)

    def save_dispatch_window(filename, title, first_day, last_day):
        start = year_start + 24 * first_day
        end = min(year_start + 24 * last_day, year_end)
        hours = np.arange(end - start)
        fig, ax = plt.subplots(figsize=(14, 6))
        ax.plot(hours, csp.power[start:end], label="Solar heat")
        ax.plot(hours, geotes.power[start:end], label="Heat to geoTES")
        ax.plot(hours, cycle.Qin[start:end], label="Heat to power cycle")
        ax.plot(hours, qload_hourly[start:end], label="Heat delivered to load")
        ax.set_title(title)
        ax.set_xlabel("Hour")
        ax.set_ylabel("Heat, MWh-th")
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.3), ncol=2)
        fig.tight_layout()
        fig.savefig(output_dir / filename, dpi=300)
        plt.close(fig)

    save_dispatch_window("January_power_flows.png", "January 27", 26, 30)
    august_1 = datetime(2021, 8, 1).timetuple().tm_yday - 1
    august_4 = datetime(2021, 8, 4).timetuple().tm_yday - 1
    save_dispatch_window("August_power_flows.png", "August 4", august_1, august_4)

    return [
        output_dir / filename
        for filename in (
            "capital_cost.png",
            "LCOE.png",
            "geoTES_SOC.png",
            "January_power_flows.png",
            "August_power_flows.png",
        )
    ]


def print_report(results):
    """Print the detailed comparison report from calculated model results."""
    plant = results.plant
    csp, cycle, geotes, econ = plant.csp, plant.power_cycle, plant.geotes, plant.economics
    year_start, year_end = results.year_start, results.year_end
    power_final_year = geotes.power[year_start:year_end]
    positive_wout = cycle.Wout[year_start:year_end]
    positive_wout = positive_wout[positive_wout > 0]

    # Mirror cost intensity metrics for external cost-basis comparisons.
    annual_solar_mwh_th = csp.solar_thermal_generated * 1000.0
    mirror_capex_per_mwh_th = (
        csp.mirror_cost / annual_solar_mwh_th if annual_solar_mwh_th > 0 else np.nan
    )
    mirror_levelized_per_mwh_th = (
        csp.mirror_cost * econ.FCR / annual_solar_mwh_th if annual_solar_mwh_th > 0 else np.nan
    )

    print("\nPOWER OUTPUTS\n")
    print(f"Maximum solar power generated             = {np.max(csp.power):6.2f} MW-th")
    print(f"Power cycle power output                  = {cycle.Wout0:6.2f} MW-e")
    print(f"Average power cycle output                = {np.mean(positive_wout) if positive_wout.size else 0.0:6.2f} MW-e")
    print(f"Max. thermal power into subsurface        = {np.max(power_final_year):6.2f} MW-th")
    print(f"Max. thermal power out of subsurface      = {-np.min(power_final_year):6.2f} MW-th")
    print(f"Charge production pump power              = {results.charge_prod_duty[0] / 1e3:6.2f} MW-e")
    print(f"Charge injection pump power               = {results.charge_inj_duty[0] / 1e3:6.2f} MW-e")
    print(f"Discharge production pump power           = {results.discharge_prod_duty[0] / 1e3:6.2f} MW-e")
    print(f"Discharge injection pump power            = {results.discharge_inj_duty[0] / 1e3:6.2f} MW-e")

    print("\nANNUAL ENERGY OUTPUTS\n")
    print(f"Available solar heat                      = {csp.available_solar_heat:6.2f} GWh-th")
    print(f"Solar heat generated                      = {csp.solar_thermal_generated:6.2f} GWh-th")
    print(f"Dumped solar heat                         = {csp.total_dumped:6.2f} GWh-th\n")
    print(f"Heat delivered to low-temp. cycle         = {cycle.Qin_tot:6.2f} GWh-th")
    print(f"Electricity generated by low-temp. cycle  = {cycle.Wout_tot:6.2f} GWh-e")
    print(f"Discharge condenser fan parasitic         = {results.discharge_air_fan:6.2f} GWh-e\n")
    print(f"Heat delivered to thermal load            = {econ.Qout:6.2f} GWh-th")
    load_capacity_factor = (
        100 * econ.Qout * 1000.0 / (results.qload * 8760)
        if results.qload else 0.0
    )
    print(f"Thermal load capacity factor              = {load_capacity_factor:6.2f} %\n")
    print(f"Heat delivered to geoTES                  = {geotes.energy_in_tot:6.2f} GWh-th")
    print(f"Heat extracted from geoTES                = {geotes.energy_out_tot:6.2f} GWh-th")
    print(f"Max. energy stored in geoTES              = {geotes.energy_capacity:6.2f} GWh-th")
    print(f"Max. hours of power delivery              = {results.geotes_max_hours:6.2f} h")
    print(f"Approx. electricity from max. hours       = {results.geotes_max_elec:6.2f} GWh-e\n")
    print(f"Net annual change in geoTES capacity      = {geotes.net_energy:6.2f} GWh-th")
    print(f"Equivalent hours of power delivery        = {results.geotes_capacity_hours:6.2f} h")
    print(f"Approx. electricity from space capacity   = {results.geotes_capacity_elec:6.2f} GWh-e\n")
    if hasattr(results, "charge_pump_energy"):
        charge_pump_consumption = results.charge_pump_energy / 1e6
    else:
        charge_pump_consumption = results.charging_hours * results.charge_prod_duty[0] / 1e6
    if hasattr(results, "discharge_pump_energy"):
        discharge_pump_consumption = results.discharge_pump_energy / 1e6
    else:
        discharge_pump_consumption = results.discharging_hours * results.discharge_prod_duty[0] / 1e6
    print(f"Charge production pump consumption        = {charge_pump_consumption:6.2f} GWh-e")
    print(f"Charge injection pump consumption         = {0.0:6.2f} GWh-e")
    print(f"Discharge production pump consumption     = {discharge_pump_consumption:6.2f} GWh-e")
    print(f"Discharge injection pump consumption      = {0.0:6.2f} GWh-e\n")
    print(f"Net electricity generated                 = {results.net_electricity:6.2f} GWh-e")
    print(f"Capacity factor                           = {results.capacity_factor:6.2f} %\n")
    print(f"Number of charging production wells       = {geotes.charge_prod_Nwell:6.2f}")
    print(f"Number of charging injection wells        = {geotes.charge_inj_Nwell:6.2f}")
    print(f"Number of discharging production wells    = {geotes.discharge_prod_Nwell:6.2f}")
    print(f"Number of discharging injection wells     = {geotes.discharge_inj_Nwell:6.2f}")
    if geotes.well_pattern_enabled:
        print(f"Production wells per pattern              = {geotes.well_pattern_prod:6.0f}")
        print(f"Injection wells per pattern               = {geotes.well_pattern_prod * geotes.well_pattern_inj_per_prod:6.0f}")
        print(f"Number of well patterns (shared field)    = {getattr(geotes, 'charge_patterns', 0):6.0f}\n")
    else:
        print("Well-pattern sizing                       = Disabled (direct sizing)\n")

    square_meters_per_acre = 4046.8564224
    solar_acres = csp.land_area / square_meters_per_acre
    print("\nAREA ESTIMATES AND ASSUMPTIONS\n")
    print(f"Solar field land area estimate            = {solar_acres:6.2f} acres")
    print(f"  Land area = mirror aperture area x {csp.land_mult:g}, converted from m2 to acres.")
    print("  Uses the Python SAM wrapper's aperture-based estimate, not a SAM land-area output.")
    print("  Row spacing, roads, setbacks and infrastructure are not explicitly sized;")
    print("  their allowance is represented only by the land multiplier.")
    if geotes.thickness > 0:
        geotes_acres = geotes.volume / geotes.thickness / square_meters_per_acre
        print(f"GeoTES subsurface footprint estimate      = {geotes_acres:6.2f} acres")
    else:
        print("GeoTES subsurface footprint estimate      = N/A (requires positive thickness)")
    temperature_difference = abs(geotes.charge_injection.T - geotes.charge_production.T)
    print(f"  Footprint = reservoir bulk volume / thickness ({geotes.thickness:g} m), converted to acres.")
    print("  Volume uses final-year maximum stored energy and rock sensible heat:")
    print("  V = E_max / [rho_rock x cp_rock x (1 - porosity) x temperature difference].")
    print(f"  rho_rock = {geotes.rho:g} kg/m3; cp_rock = {geotes.cp:g} J/(kg K);")
    print(f"  porosity = {geotes.void:g}; temperature difference = {temperature_difference:g} C.")
    print("  Assumes uniform use of the full thickness and temperature range;")
    print("  excludes pore-water heat capacity, thermal sweep and well-spacing constraints.")
    print("  GeoTES acreage is not surface land required for wells or infrastructure.")
    print("  Solar and GeoTES areas are not added; their footprints may overlap.\n")

    print("\nSUBSURFACE COST RESULTS\n")
    print(f"Total Exploration Cost          = {results.exploration_cost / 1e6:6.2f} M$")
    print(f"Permitting cost                 = {results.permitting_cost / 1e6:6.2f} M$\n")
    # For UTES, this combines the hot and cold drilling costs that JDM prints separately.
    print(f"Total Charge Drilling Cost      = {(results.charge_drill_prod + results.charge_drill_inj) / 1e6:6.2f} M$")
    print(f"Charge production pump cost     = {results.charge_prod_duty[1] / 1e6:6.2f} M$")
    print(f"Charge injection pump cost      = {results.charge_inj_duty[1] / 1e6:6.2f} M$")
    print(f"Charge flow line cost           = {results.charge_flowline / 1e6:6.2f} M$\n")
    print(f"Total Discharge Drilling Cost   = {(results.discharge_drill_prod + results.discharge_drill_inj) / 1e6:6.2f} M$")
    print(f"Discharge production pump cost  = {results.discharge_prod_duty[1] / 1e6:6.2f} M$")
    print(f"Discharge injection pump cost   = {results.discharge_inj_duty[1] / 1e6:6.2f} M$")
    print(f"Discharge flow line cost        = {results.discharge_flowline / 1e6:6.2f} M$\n")
    print(f"Subsurface Capital Cost         = {results.subsurface_capital / 1e6:6.2f} M$")
    print(f"Subsurface O&M Cost             = {results.subsurface_om / 1e6:6.2f} M$")
    storage_capital = results.subsurface_capital / (geotes.energy_capacity * 1e6) if geotes.energy_capacity else 0.0
    print(f"Capital cost of storage         = {storage_capital:6.2f} $/kWh-th\n")

    print("SURFACE COST RESULTS\n")
    print(f"Solar field cost                = {csp.total_cost / 1e6:6.2f} M$")
    print(f"Mirror cost                     = {csp.mirror_cost / 1e6:6.2f} M$")
    print(f"Mirror CAPEX intensity          = {mirror_capex_per_mwh_th:6.2f} $/MWh-th")
    print(f"Mirror levelized CAPEX only     = {mirror_levelized_per_mwh_th:6.2f} $/MWh-th")
    print("  Basis: final-year solar heat generated (MWh-th/yr).")
    print(f"Low-temp. power cycle cost      = {cycle.total_cost / 1e6:6.2f} M$\n")
    print(f"Surface capital cost            = {econ.surface_capital_cost / 1e6:6.2f} M$")
    print(f"Surface O&M cost                = {econ.OnM_surface / 1e6:6.2f} M$\n")

    print("TOTAL COST RESULTS\n")
    print(f"Total capital cost              = {econ.total_capital_cost / 1e6:6.2f} M$")
    print(f"LCOE                            = {econ.LCOE:6.3f} $/kWh-e")
    print(f"LCOH                            = {econ.LCOH:6.3f} $/kWh-th")
    print(f"GeoTES contribution to LCOE     = {results.geotes_lcoe:6.3f} $/kWh-e\n")
    print(f"Cost results including an investment tax credit of {100 * econ.ITC:4.2f}%")
    print(f"Total capital cost (ITC)        = {econ.total_capital_cost_ITC / 1e6:6.2f} M$")
    print(f"LCOE (ITC)                      = {econ.LCOE_ITC:6.3f} $/kWh-e")
    print(f"LCOH (ITC)                      = {econ.LCOH_ITC:6.3f} $/kWh-th")
    print(f"GeoTES contribution to LCOE (ITC) = {results.geotes_lcoe_itc:6.3f} $/kWh-e\n")


def export_report(results, output_dir):
    """Save the console report and model inputs to a timestamped Excel workbook."""
    report_buffer = io.StringIO()
    with redirect_stdout(report_buffer):
        print_report(results)

    workbook = Workbook()
    report_sheet = workbook.active
    report_sheet.title = "Report"
    report_sheet.column_dimensions["A"].width = 110
    for line in report_buffer.getvalue().splitlines():
        cell = report_sheet.cell(row=report_sheet.max_row + 1, column=1, value=line)
        cell.alignment = Alignment(vertical="top", wrap_text=True)

    input_sheet = workbook.create_sheet("Run Inputs")
    input_sheet.append(["Section", "Parameter", "Value"])
    for cell in input_sheet[1]:
        cell.font = Font(bold=True)

    input_sections = (
        "system", "phases", "operating_hours", "csp_specs", "csp_costs",
        "ltpc_type", "ltpc_design", "ltpc_costs", "gtes_settings", "qload",
        "reversible_wells", "gtes_flowrate", "gtes_props", "finance",
        "finance_baseline_offsets", "exploration_specs", "engineering",
    )
    for section_name in input_sections:
        section_value = getattr(user_inputs, section_name)
        if isinstance(section_value, dict):
            for parameter, value in section_value.items():
                input_sheet.append(
                    [section_name, parameter, json.dumps(value, default=str)]
                )
        else:
            input_sheet.append(
                [section_name, section_name, json.dumps(section_value, default=str)]
            )

    input_sheet.freeze_panes = "A2"
    input_sheet.auto_filter.ref = input_sheet.dimensions
    input_sheet.column_dimensions["A"].width = 26
    input_sheet.column_dimensions["B"].width = 30
    input_sheet.column_dimensions["C"].width = 70

    output_path = Path(output_dir) / (
        f"GeoTES_TEA_report_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    )
    workbook.save(output_path)
    return output_path
