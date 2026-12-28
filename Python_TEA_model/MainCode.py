"""Thin entry point for the split CSP–GeoTES TEA model."""

import CSP_GeoTES_user_inputs as user_inputs
from plant_setup import initialize_plant
from plant_dispatch import run_dispatch
from plant_costing import calculate_costs
from plant_costing import evaluate_energy_balances
from plant_report import export_figures, export_report, print_report


def main():
    """Coordinate the model stages; calculations live in their own modules."""
    user_inputs.output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Verified output directory exists at: {user_inputs.output_dir}")

    plant = initialize_plant()
    qload_hourly = run_dispatch(plant)
    evaluate_energy_balances(plant, qload_hourly)
    calculate_costs(plant, qload_hourly)
    print_report(plant)
    if user_inputs.system["save_figs"]:
        figure_paths = export_figures(plant, user_inputs.output_dir)
        print(f"Figures exported to: {user_inputs.output_dir} ({len(figure_paths)} files)")
    else:
        print("Figure export disabled (user_inputs.system['save_figs'] is False).")
    
    # Write output to a file
    report_path = export_report(plant, user_inputs.output_dir)
    print(f"Excel report exported to: {report_path}")
    return plant, qload_hourly


if __name__ == "__main__":
    plant, qload_hourly = main()
