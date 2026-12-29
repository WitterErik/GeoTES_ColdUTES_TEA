"""Read economic output sheets from the FY27Q1 reporting folder."""

from pathlib import Path
from textwrap import fill
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


# separate LCOE categories
# 1: Subsurface & Wellfield: exploration, permitting, hot/cold drilling, subsurface pumps
# 2. Surface Transport & Power: flow line and low-temp power cycle
# 3. Solar Thermal: CSP
# 4: Total O&M: subsurface & surface operations

REPORTING_FOLDER = Path(r"C:\Users\rbarney\Box Sync\GeoTES-DemoWithPRM\Reporting\FY27Q1")
SHEET_NAME = "economic outputs"
OUTPUT_FOLDER = Path(__file__).resolve().parent / "Outputs"
LCOE_CATEGORIES = {
    "Subsurface & Wellfield": [
        "Exploration LCOE, $/kWh", "Permitting, LCOE, $/kWh",
        "Hot well drilling, LCOE, $/kWh", "Cold well drilling, LCOE, $/kWh",
        "Subsurface pumps, LCOE, $/kWh",
    ],
    "Surface Transport & Power": ["Flow line, LCOE, $/kWh", "Low-temp. power cycle, LCOE, $/kWh"],
    "Solar Thermal (CSP)": ["CSP, LCOE, $/kWh"],
    "Total O&M": ["Subsurface O&M, $/kWh", "Surface O&M, $/kWh"],
}
TOTAL_LCOE = "LCOE, $/kWh"
ITC_LCOE = "LCOE (inc. ITC), $/kWh"
CASE_LABELS = {
    "Results/1-spot/1 MW solar field": "1 MW Solar",
    "Results/1-spot/2 MW solar field": "2 MW Solar",
    "Results/Demo/baseline_costs_dispatch_3h_a_day": "Baseline 3 hr",
    "Results/Demo/reduce_CSP_cost_dispatch_3h_a_day": "Red. CSP 3hr",
    "Results/Demo/reduce_CSP_cost_dispatch_6h_a_day": "Red. CSP 6hr",
    "Results/Commercial/baseline_costs": "Baseline cost",
    "Results/Commercial/reduce_CSP_costs": "Red. CSP",
    "Results/Commercial/reduce_CSP_and_increase_flow_rate": "Red. CSP inc. flow",
}
GROUP_LABELS = {"1-spot": "One Spot", "Demo": "Demo", "Commercial": "Commercial"}
GROUP_POWER = {"1-spot": "100 kW", "Demo": "15 MW", "Commercial": "45 MW"}


def read_economic_outputs(folder=REPORTING_FOLDER):
    """Return sheets keyed by each workbook's path relative to the folder."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"Reporting folder not found: {folder}")

    outputs = {}
    for workbook_path in sorted(folder.rglob("*")):
        if (not workbook_path.is_file() or workbook_path.name.startswith("~$")
                or workbook_path.suffix.lower() not in {".xlsx", ".xlsm"}):
            continue
        relative_path = workbook_path.relative_to(folder)
        try:
            with pd.ExcelFile(workbook_path) as workbook:
                sheet = next(
                    (name for name in workbook.sheet_names
                     if name.strip().casefold() == SHEET_NAME),
                    None,
                )
                if sheet is None:
                    warnings.warn(f"No '{SHEET_NAME}' sheet in {relative_path}")
                    continue
                outputs[relative_path] = pd.read_excel(workbook, sheet_name=sheet)
        except (OSError, ValueError, ImportError) as error:
            warnings.warn(f"Could not read {relative_path}: {error}")
    return outputs


def summarize_lcoe(economic_outputs):
    """Collect pre-ITC contributions and reported LCOE totals by workbook."""
    if not economic_outputs:
        raise ValueError("No economic output sheets were found.")

    rows = []
    required = [name for names in LCOE_CATEGORIES.values() for name in names] + [TOTAL_LCOE, ITC_LCOE]
    for workbook_path, table in economic_outputs.items():
        if not {"Parameter", "Value"}.issubset(table.columns):
            raise ValueError(f"Missing Parameter or Value column in {workbook_path}")
        parameters = table[table["Parameter"].isin(required)]
        if parameters["Parameter"].duplicated().any():
            raise ValueError(f"Duplicate LCOE parameters in {workbook_path}")
        values = parameters.set_index("Parameter")["Value"]
        missing = set(required) - set(values.index)
        if missing:
            raise ValueError(f"Missing LCOE parameters in {workbook_path}: {sorted(missing)}")
        values = pd.to_numeric(values, errors="raise")
        if not np.isfinite(values.to_numpy()).all():
            raise ValueError(f"Non-finite LCOE values in {workbook_path}")

        row = {"Case": workbook_path.parent.as_posix(), "Workbook": workbook_path.as_posix()}
        row.update({category: values.loc[names].sum() for category, names in LCOE_CATEGORIES.items()})
        difference = values[TOTAL_LCOE] - sum(row[category] for category in LCOE_CATEGORIES)
        if difference < -1e-10:
            raise ValueError(f"LCOE contributions exceed the reported total in {workbook_path}")
        row["Unallocated difference"] = max(0.0, difference)
        row["Reported total LCOE"] = values[TOTAL_LCOE]
        row["Reported LCOE (inc. ITC)"] = values[ITC_LCOE]
        rows.append(row)
    return pd.DataFrame(rows)


def plot_lcoe_comparison(summary, chart_path, title):
    """Save a stacked chart of the reported LCOE contributions."""
    case_order = {case: index for index, case in enumerate(CASE_LABELS)}
    summary = summary.sort_values("Case", key=lambda cases: cases.map(case_order).fillna(len(case_order)),
                                  kind="stable")
    figure, axis = plt.subplots(figsize=(16 if len(summary) > 3 else 10, 8))
    groups = [case.removeprefix("Results/").split("/")[0] for case in summary["Case"]]
    group_changes = [index for index in range(1, len(groups)) if groups[index] != groups[index - 1]]
    gaps = np.zeros(len(summary))
    gaps[group_changes] = 0.7
    positions = np.arange(len(summary)) + np.cumsum(gaps)
    bottom = np.zeros(len(summary))
    categories = list(LCOE_CATEGORIES)
    colors = ["#4477aa", "#228833", "#ee9944", "#aa3377"]
    for category, color in zip(categories, colors):
        values = summary[category].to_numpy()
        axis.bar(positions, values, bottom=bottom, label=category, color=color)
        bottom += values
    itc_values = summary["Reported LCOE (inc. ITC)"].to_numpy()
    axis.hlines(itc_values, positions - 0.4, positions + 0.4, colors="white", linewidths=3.5, zorder=4)
    axis.hlines(itc_values, positions - 0.4, positions + 0.4, colors="black", linestyles="--",
                linewidths=1.5, label="LCOE (inc. ITC)", zorder=5)
    axis.set_xticks(positions)
    labels = [CASE_LABELS.get(case, fill(case.removeprefix("Results/").replace("_", " "), width=20))
              for case in summary["Case"]]
    axis.set_xticklabels(labels, fontsize=8, rotation=45, ha="right")
    if group_changes:
        separators = [positions[0] - 0.5]
        separators.extend((positions[index - 1] + positions[index]) / 2 for index in group_changes)
        separators.append(positions[-1] + 0.5)
        for separator in separators:
            axis.plot([separator, separator], [0, -0.28], color="#bbbbbb", linewidth=0.8,
                      transform=axis.get_xaxis_transform(), clip_on=False)
        for group, group_label in GROUP_LABELS.items():
            group_positions = positions[summary["Case"].str.startswith(f"Results/{group}/").to_numpy()]
            if len(group_positions):
                group_label = f"{group_label} ({GROUP_POWER[group]})"
                axis.text(group_positions.mean(), -0.23, group_label, transform=axis.get_xaxis_transform(),
                          ha="center", va="top")
    axis.set_ylabel("LCOE ($/kWh)")
    axis.set_title(title)
    axis.legend(loc="upper left", bbox_to_anchor=(1.01, 1))
    axis.set_axisbelow(True)
    axis.grid(axis="y", alpha=0.25)
    figure.tight_layout()
    figure.savefig(chart_path, dpi=300, bbox_inches="tight")


def save_lcoe_comparison(summary, output_folder=OUTPUT_FOLDER):
    """Save the LCOE data and charts for all cases and each result group."""
    output_folder = Path(output_folder)
    output_folder.mkdir(parents=True, exist_ok=True)
    csv_path = output_folder / "lcoe_comparison.csv"
    chart_path = output_folder / "lcoe_comparison.png"
    summary.to_csv(csv_path, index=False)
    plot_lcoe_comparison(summary, chart_path, "LCOE by case (before ITC)")
    for group, power in GROUP_POWER.items():
        group_summary = summary[summary["Case"].str.startswith(f"Results/{group}/")]
        if group_summary.empty:
            warnings.warn(f"No results found for {group}")
            continue
        group_chart_path = output_folder / f"lcoe_comparison_{group.lower()}.png"
        plot_lcoe_comparison(group_summary, group_chart_path, f"{GROUP_LABELS[group]} ({power}) LCOE (before ITC)")
        print(f"  {group} chart: {group_chart_path}")
    return csv_path, chart_path


if __name__ == "__main__":
    economic_outputs = read_economic_outputs()
    lcoe_summary = summarize_lcoe(economic_outputs)
    csv_path, chart_path = save_lcoe_comparison(lcoe_summary)
    print(f"Saved LCOE comparison for {len(lcoe_summary)} workbook(s):")
    print(f"  Values: {csv_path}")
    print(f"  Chart:  {chart_path}")
    plt.show()