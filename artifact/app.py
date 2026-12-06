import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from main import load_model, load_rules, check_model, model_info, summarise_dimensions

RULES = load_rules(Path(__file__).parent / "rules.json")

COLUMNS = ["step_id", "type", "global_id", "name", "passed", "status", "evidence"]
STATUS = {
  "Passed": "🟢 Pass",
  "Partial": "🟠 Partial",
  "Failed": "🔴 Fail",
  "Not assessed": "⚪ Not assessed",
}

DIMENSIONS = [
  "Information presence",
  "Machine-readability",
  "Entity linkage",
  "Consistency and structure",
  "Lifecycle integration potential",
]


def summary(result, rule):
  if not result["total"]:
    return "No applicable entities"
  text = f"{result['passed']:,}/{result['total']:,} pass"
  if rule["target"] != "IfcProject":
    text += f" ({result['percentage']}%)"
  return text


@st.cache_data(show_spinner=False)
def analyse(data, rules):
  with tempfile.NamedTemporaryFile(suffix=".ifc") as model_file:
    model_file.write(data)
    model_file.flush()
    model = load_model(model_file.name)
    results = check_model(model, rules)
    for result in results:
      result["elements"] = pd.DataFrame(result["elements"], columns=COLUMNS)
    return model_info(model), results


st.set_page_config(page_title="IFC rule checker", layout="wide")
st.title("IFC rule checker")
st.caption("Find information gaps in your IFC model.")

with st.expander("About these checks"):
  st.write(
    "These checks assess information in the IFC export, not design correctness "
    "or complete Digital Twin readiness. Percentages show how many entities "
    "satisfy each check."
  )
  st.write(
    "Missing information may exist in the source model or other systems. "
    "Review the evidence before making changes."
  )
  rule_descriptions = []
  for rule in RULES:
    scope = rule["target"]
    if rule.get("exclude"):
      scope += f"; excludes {', '.join(rule['exclude'])}"
    searched_names = rule.get("attributes", rule.get("property_names", []))
    rule_descriptions.append({
      "Rule": rule["id"],
      "Check": rule["label"],
      "MBD category": rule["mbd_category"],
      "Dimension": rule["dimension"],
      "Priority": rule["priority"],
      "Condition": rule["condition"],
      "Scope": scope,
      "Searched names": ", ".join(searched_names),
    })
  st.dataframe(rule_descriptions, hide_index=True)

uploads = st.file_uploader("IFC models", type="ifc", accept_multiple_files=True)
if not uploads:
  st.info("Select one or more IFC files to check them against the rules.")
  st.stop()

models = {}
progress = st.progress(0.0)
for index, upload in enumerate(uploads):
  progress.progress(
    index / len(uploads),
    text=f"Checking {upload.name} ({index + 1}/{len(uploads)})...",
  )
  try:
    models[upload.name] = analyse(upload.getvalue(), RULES)
  except Exception as error:
    st.error(f"Could not assess {upload.name}: {error}")
progress.empty()
if not models:
  st.stop()

st.header("Comparison")
comparison_columns = {}
for name, (info, results) in models.items():
  model_summaries = []
  for result, rule in zip(results, RULES):
    status_label = STATUS[result["status"]]
    model_summaries.append(f"{status_label} · {summary(result, rule)}")
  comparison_columns[name] = model_summaries

comparison = pd.DataFrame(
  {
    "MBD category": [rule["mbd_category"] for rule in RULES],
    "Priority": [rule["priority"] for rule in RULES],
    **comparison_columns,
  },
  index=[f"{rule['id']} {rule['label']}" for rule in RULES],
)
st.dataframe(comparison)
st.caption(
  "🟢 All pass · 🟠 Some pass · 🔴 None pass · ⚪ Not assessed. "
  "Colours show coverage, not severity. "
  "Priorities are proposed and not yet validated."
)

st.header("Readiness dimensions")
dimension_summaries = {
  name: summarise_dimensions(results, RULES)
  for name, (info, results) in models.items()
}
found = {dimension for counts in dimension_summaries.values() for dimension in counts}
dimensions = [d for d in DIMENSIONS if d in found] + sorted(found - set(DIMENSIONS))
dimension_columns = {
  "Rules": [sum(next(iter(dimension_summaries.values()))[d].values()) for d in dimensions],
}
for name, counts in dimension_summaries.items():
  dimension_columns[name] = [
    " · ".join(
      f"{counts[d][status]} {STATUS[status]}" for status in STATUS if counts[d][status]
    )
    for d in dimensions
  ]
st.dataframe(pd.DataFrame(dimension_columns, index=dimensions))
st.caption(
  "Outcomes of the implemented rules, grouped by the dimension each rule informs. "
  "These counts are not a readiness score."
)

st.header("Details")
for tab, (name, (info, results)) in zip(st.tabs(list(models)), models.items()):
  with tab:
    schema, elements, relationships = st.columns(3)
    schema.metric("Schema version", info["schema"])
    elements.metric("Elements", info["elements"])
    relationships.metric("Relationships", info["relationships"])

    outcome_labels = []
    for status in STATUS:
      count = sum(result["status"] == status for result in results)
      outcome_labels.append(f"{count} {status.lower()}")
    st.caption("Rule outcomes: " + " · ".join(outcome_labels))

    for result, rule in zip(results, RULES):
      title = f"{STATUS[result['status']]} · {result['label']} — {summary(result, rule)}"
      with st.expander(title):
        st.caption(
          f"{rule['mbd_category']} · {rule['dimension']} · {rule['priority']}"
        )
        st.caption(f"{rule['impact']} Next step: {rule['action']}")
        table = result["elements"]
        if table.empty:
          st.info("No applicable entities; this rule was not assessed.")
          continue
        type_summary = (
          table.groupby(["type", "status"])
          .size()
          .unstack(fill_value=0)
          .rename(columns={"Passed": "Pass", "Failed": "Fail"})
          .rename_axis("IFC type")
          .reset_index()
        )
        st.dataframe(type_summary, hide_index=True)
        key = f"{name}-{result['id']}"
        status_filter, type_filter = st.columns([1, 3])
        selected_status = status_filter.radio(
          "Show", ["Needs attention", "Passed", "All"],
          horizontal=True, key=f"{key}-status",
        )
        selected_types = type_filter.multiselect(
          "IFC type", sorted(table["type"].unique()), key=f"{key}-type",
        )

        if selected_status == "Passed":
          table = table[table["passed"]]
        elif selected_status == "Needs attention":
          table = table[~table["passed"]]
        if selected_types:
          table = table[table["type"].isin(selected_types)]

        st.caption(f"Showing {len(table):,} of {result['total']:,} applicable entities")
        st.dataframe(
          table.assign(status=table["status"].map(STATUS)),
          hide_index=True,
          column_order=["step_id", "type", "global_id", "name", "status", "evidence"],
          column_config={
            "step_id": "IFC instance",
            "type": "IFC type",
            "global_id": "GlobalId",
            "name": "Name",
            "status": "Finding",
            "evidence": "Evidence / explanation",
          },
        )
