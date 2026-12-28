"""SAM coupling and hourly plant/GeoTES dispatch."""

import numpy as np

import CSP_GeoTES_user_inputs as user_inputs
from SAM.call_SAM import call_SAM


def run_dispatch(plant):
    """Run SAM and dispatch CSP, power cycle, GeoTES, and configured thermal load."""
    csp = plant.csp
    power_cycle = plant.power_cycle
    geotes = plant.geotes
    n_years = plant.n_years
    total_hours = plant.total_hours

    print("☁️  Simulating meteorological solar performance (call_SAM)...")
    sam_output = call_SAM(csp, power_cycle)

    if csp.mirror_aperture_source == "user":
        csp.mirror_aperture = csp.get_manual_mirror_aperture()
    else:
        csp.mirror_aperture = sam_output.mirror_area

    if csp.land_area_source == "user":
        csp.land_area = csp.get_manual_land_area()
    else:
        csp.land_area = sam_output.land_area
    csp.nominal_eff = sam_output.nominal_eff
    csp.annual_eff = sam_output.annual_eff
    csp.DNI = sam_output.DNI

    csp.power = np.maximum(
        np.tile(np.asarray(sam_output.field_thermal_power, dtype=float).ravel(), n_years),
        0.0,
    )
    power_cycle.Tamb = np.tile(np.asarray(sam_output.Tamb, dtype=float).ravel(), n_years)

    csp.dumped = np.zeros(total_hours, dtype=float)
    power_cycle.Qin = np.zeros(total_hours, dtype=float)
    qload = float(user_inputs.qload)
    qload_hourly = np.zeros(total_hours, dtype=float)

    dt = 1.0
    power_cycle.Qin[0] = csp.power[0]
    power_cycle.interpolate_off_design(0)

    print(f"⏳ Running {total_hours}-hour plant dispatch loop...")
    dispatch_profile = str(
        user_inputs.system.get("dispatch_profile", "thermal_load")
    ).lower()

    if dispatch_profile == "jdm":
        qload = 0.0
        qload_hourly = np.zeros(total_hours, dtype=float)

        for i in range(1, total_hours):
            geotes.E[i] = geotes.E[i - 1]
            hour = (i % 24) + 1
            hour_of_year = (i % 8760) + 1

            if user_inputs.phases["phase1"][0] <= hour_of_year < user_inputs.phases["phase1"][1]:
                operates_power_cycle = (
                    hour in user_inputs.operating_hours["op_hour1"]
                )
            elif user_inputs.phases["phase2"][0] <= hour_of_year < user_inputs.phases["phase2"][1]:
                operates_power_cycle = (
                    hour in user_inputs.operating_hours["op_hour2"]
                )
            else:
                operates_power_cycle = (
                    hour in user_inputs.operating_hours["op_hour3"]
                )

            if operates_power_cycle:
                if csp.power[i] > power_cycle.Qin0:
                    power_cycle.Qin[i] = power_cycle.Qin0
                    power_cycle.interpolate_off_design(i)
                    available_charge = csp.power[i] - power_cycle.Qin0
                    if available_charge < geotes.max_charge_rate:
                        geotes.Q[i] = available_charge
                    else:
                        geotes.Q[i] = geotes.max_charge_rate
                        csp.dumped[i] = available_charge - geotes.max_charge_rate
                    geotes.E[i] = (
                        geotes.E[i - 1]
                        + geotes.Q[i] * dt * geotes.recovery
                    )
                else:
                    required_discharge = power_cycle.Qin0 - csp.power[i]
                    if required_discharge * dt < geotes.E[i - 1]:
                        geotes.Q[i] = -required_discharge
                        geotes.E[i] = geotes.E[i - 1] + geotes.Q[i]
                        power_cycle.Qin[i] = power_cycle.Qin0
                        power_cycle.interpolate_off_design(i)
                    else:
                        geotes.Q[i] = -geotes.E[i - 1] / dt
                        geotes.E[i] = geotes.E[i - 1] + geotes.Q[i]
                        power_cycle.Qin[i] = csp.power[i] - geotes.Q[i]
                        power_cycle.interpolate_off_design(i)
            else:
                available_charge = csp.power[i]
                if available_charge < geotes.max_charge_rate:
                    geotes.Q[i] = available_charge
                else:
                    geotes.Q[i] = geotes.max_charge_rate
                    csp.dumped[i] = available_charge - geotes.max_charge_rate
                geotes.E[i] = (
                    geotes.E[i - 1]
                    + geotes.Q[i] * dt * geotes.recovery
                )

        return qload_hourly

    for i in range(1, total_hours):
        geotes.E[i] = geotes.E[i - 1]
        hour = (i % 24) + 1
        # MATLAB resets houry to 1 at the start of each 8760-hour year.
        hour_of_year = (i % 8760) + 1

        if user_inputs.phases["phase1"][0] <= hour_of_year < user_inputs.phases["phase1"][1]:
            operates_power_cycle = hour in user_inputs.operating_hours["op_hour1"]
        elif user_inputs.phases["phase2"][0] <= hour_of_year < user_inputs.phases["phase2"][1]:
            operates_power_cycle = hour in user_inputs.operating_hours["op_hour2"]
        else:
            operates_power_cycle = hour in user_inputs.operating_hours["op_hour3"]

        if operates_power_cycle:
            if csp.power[i] > power_cycle.Qin0 + qload:
                power_cycle.Qin[i] = power_cycle.Qin0
                power_cycle.interpolate_off_design(i)
                qload_hourly[i] = qload
                available_charge = csp.power[i] - power_cycle.Qin0 - qload
                geotes.Q[i] = min(available_charge, geotes.max_charge_rate)
                csp.dumped[i] = max(available_charge - geotes.max_charge_rate, 0.0)
                geotes.E[i] = (
                    geotes.E[i - 1] + geotes.Q[i] * dt * geotes.recovery
                )
            else:
                required_discharge = power_cycle.Qin0 + qload - csp.power[i]
                if required_discharge * dt < geotes.E[i - 1]:
                    geotes.Q[i] = -required_discharge
                    geotes.E[i] = geotes.E[i - 1] + geotes.Q[i]
                    power_cycle.Qin[i] = power_cycle.Qin0
                    power_cycle.interpolate_off_design(i)
                    qload_hourly[i] = qload
                else:
                    geotes.Q[i] = -geotes.E[i - 1] / dt
                    geotes.E[i] = geotes.E[i - 1] + geotes.Q[i]
                    if csp.power[i] + geotes.Q[i] > power_cycle.Qin0:
                        power_cycle.Qin[i] = power_cycle.Qin0
                        power_cycle.interpolate_off_design(i)
                        qload_hourly[i] = csp.power[i] + geotes.Q[i] - power_cycle.Qin0
                    else:
                        power_cycle.Qin[i] = csp.power[i] - geotes.Q[i]
                        power_cycle.interpolate_off_design(i)
        elif csp.power[i] > qload:
            qload_hourly[i] = qload
            available_charge = csp.power[i] - qload
            geotes.Q[i] = min(available_charge, geotes.max_charge_rate)
            csp.dumped[i] = max(available_charge - geotes.max_charge_rate, 0.0)
            geotes.E[i] = (
                geotes.E[i - 1] + geotes.Q[i] * dt * geotes.recovery
            )
        else:
            required_discharge = qload - csp.power[i]
            if required_discharge * dt < geotes.E[i - 1]:
                geotes.Q[i] = -required_discharge
                geotes.E[i] = geotes.E[i - 1] + geotes.Q[i]
                qload_hourly[i] = qload
            else:
                geotes.Q[i] = -geotes.E[i - 1] / dt
                geotes.E[i] = geotes.E[i - 1] + geotes.Q[i]
                qload_hourly[i] = csp.power[i] - geotes.Q[i]

    return qload_hourly
