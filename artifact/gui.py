"""Iteration 2: web interface of the IFC rule checker (Streamlit).

Checks one or more uploaded IFC models with the shared rule engine
(checker.py) and reports the results in four sections: the validation
criteria, a comparison between models, the readiness dimensions and the
details per entity. The base rule set (rules.json) can be downloaded, edited
and uploaded again as a custom rule set.

Run with:  pixi run gui
"""
import json
import tempfile
from collections import Counter
from pathlib import Path

import ifcopenshell
import pandas as pd
import streamlit as st

from checker import check_model, load_rules, model_info, summarise_dimensions, validate_rules

BASE_RULES_PATH = Path(__file__).parent / "rules.json"

# Traffic-light labels for the four outcomes. They show how far a condition is
# satisfied, not how serious a gap is.
STATUS = {
  "Passed": "🟢 Pass",
  "Partial": "🟠 Partial",
  "Failed": "🔴 Fail",
  "Not assessed": "⚪ Not assessed",
}

# The five readiness dimensions of the framework, in the order they are shown.
DIMENSIONS = [
  "Information presence",
  "Machine-readability",
  "Entity linkage",
  "Consistency and structure",
  "Lifecycle integration potential",
]


def summary(result, rule):
  """Describe a rule result in one line, for example '5,626/5,684 pass (99.0%)'."""
  if not result["total"]:
    return "No applicable entities"
  text = f"{result['passed']:,}/{result['total']:,} pass"
  # A model has a single project, so a percentage adds nothing there.
  if rule["target"] != "IfcProject":
    text += f" ({result['percentage']}%)"
  return text


# Cached: Streamlit reruns this script on every click, the check runs only
# when the file or the rule set changes.
@st.cache_data(show_spinner=False)
def analyse(data, rules):
  """Check the bytes of one IFC file and return the model information and results."""
  # IfcOpenShell opens a file by its path, while an upload arrives as bytes.
  with tempfile.NamedTemporaryFile(suffix=".ifc") as model_file:
    model_file.write(data)
    model_file.flush()
    model = ifcopenshell.open(model_file.name)
    results = check_model(model, rules)
    # Tables make the entity rows easy to filter and display.
    for result in results:
      result["elements"] = pd.DataFrame(result["elements"])
    return model_info(model), results


st.set_page_config(page_title="IFC rule checker", layout="wide")
st.title("IFC rule checker")
st.caption("Find information gaps in your IFC model.")

# --- Validation criteria: what is checked, and with which rule set -----------
about = st.expander("Validation criteria")
about.write(
  "These checks assess information in the IFC export, not design correctness "
  "or complete Digital Twin readiness. Percentages show how many entities "
  "satisfy each check."
)
about.write(
  "Missing information may exist in the source model or other systems. "
  "Review the evidence before making changes."
)
about.download_button(
  "Download base rule set", BASE_RULES_PATH.read_bytes(),
  file_name="rules.json", mime="application/json",
)
rules_upload = about.file_uploader("Custom rule set (optional)", type="json")

# The base rule set applies unless a usable custom rule set is uploaded.
rules = load_rules(BASE_RULES_PATH)
if rules_upload:
  # Invalid JSON also raises a ValueError, so one message covers both cases.
  try:
    rules = json.loads(rules_upload.getvalue())
    validate_rules(rules)
  except ValueError as error:
    st.error(f"Rule set not usable: {error}")
    st.stop()
  st.caption(f"Using custom rule set: {rules_upload.name} ({len(rules)} rules)")

rule_descriptions = []
for rule in rules:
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
about.dataframe(rule_descriptions, hide_index=True)

# --- Input: the IFC models to check ------------------------------------------
uploads = st.file_uploader("IFC models", type="ifc", accept_multiple_files=True)
if not uploads:
  st.info("Select one or more IFC files to check them against the rules.")
  st.stop()

# Check every model; one that cannot be read is reported and skipped.
models = {}
progress = st.progress(0.0)
for index, upload in enumerate(uploads):
  progress.progress(
    index / len(uploads),
    text=f"Checking {upload.name} ({index + 1}/{len(uploads)})...",
  )
  try:
    models[upload.name] = analyse(upload.getvalue(), rules)
  except Exception as error:
    st.error(f"Could not assess {upload.name}: {error}")
progress.empty()
if not models:
  st.stop()

# --- Comparison: one row per rule, one column per model ----------------------
st.header("Comparison")
comparison_columns = {}
for name, (info, results) in models.items():
  model_summaries = []
  for result, rule in zip(results, rules):
    status_label = STATUS[result["status"]]
    model_summaries.append(f"{status_label} · {summary(result, rule)}")
  comparison_columns[name] = model_summaries

comparison = pd.DataFrame(
  {
    "MBD category": [rule["mbd_category"] for rule in rules],
    "Priority": [rule["priority"] for rule in rules],
    **comparison_columns,
  },
  index=[f"{rule['id']} {rule['label']}" for rule in rules],
)
st.dataframe(comparison)
st.caption(
  "🟢 All pass · 🟠 Some pass · 🔴 None pass · ⚪ Not assessed. "
  "Colours show coverage, not severity. "
  "Priorities are proposed and not yet validated."
)

# --- Readiness dimensions: rule outcomes grouped by dimension ----------------
st.header("Readiness dimensions")
rules_per_dimension = Counter(rule["dimension"] for rule in rules)
# Framework order first, then any dimension that a custom rule set adds.
dimensions = (
  [d for d in DIMENSIONS if d in rules_per_dimension]
  + sorted(set(rules_per_dimension) - set(DIMENSIONS))
)
dimension_columns = {"Rules": [rules_per_dimension[d] for d in dimensions]}
for name, (info, results) in models.items():
  counts = summarise_dimensions(results, rules)
  # For example "2 🟢 Pass · 1 🔴 Fail"; outcomes that do not occur are left out.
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

# --- Details: one tab per model, one expander per rule -----------------------
st.header("Details")
for tab, (name, (info, results)) in zip(st.tabs(list(models)), models.items()):
  with tab:
    schema, elements, relationships = st.columns(3)
    schema.metric("Schema version", info["schema"])
    elements.metric("Elements", info["elements"])
    relationships.metric("Relationships", info["relationships"])

    # How many rules ended in each outcome for this model.
    outcome_labels = []
    for status in STATUS:
      count = sum(result["status"] == status for result in results)
      outcome_labels.append(f"{count} {status.lower()}")
    st.caption("Rule outcomes: " + " · ".join(outcome_labels))

    for result, rule in zip(results, rules):
      title = f"{STATUS[result['status']]} · {result['label']} — {summary(result, rule)}"
      with st.expander(title):
        # Why the information matters and what the user can do about a gap.
        st.caption(
          f"{rule['mbd_category']} · {rule['dimension']} · {rule['priority']}"
        )
        st.caption(f"{rule['impact']} Next step: {rule['action']}")
        table = result["elements"]
        if table.empty:
          st.info("No applicable entities; this rule was not assessed.")
          continue

        # Findings per IFC type, to see whether gaps sit in assemblies or components.
        type_summary = (
          table.groupby(["type", "status"])
          .size()
          .unstack(fill_value=0)
          .rename(columns={"Passed": "Pass", "Failed": "Fail"})
          .rename_axis("IFC type")
          .reset_index()
        )
        st.dataframe(type_summary, hide_index=True)

        # Filters for the entity table; the key keeps the widgets of each
        # model and rule apart.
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
          table = table[table["status"] == "Passed"]
        elif selected_status == "Needs attention":
          table = table[table["status"] != "Passed"]
        if selected_types:
          table = table[table["type"].isin(selected_types)]

        # Every assessed entity with its finding and the evidence behind it.
        st.caption(f"Showing {len(table):,} of {result['total']:,} applicable entities")
        st.dataframe(
          table.assign(status=table["status"].map(STATUS)),
          hide_index=True,
          column_config={
            "step_id": "IFC instance",
            "type": "IFC type",
            "global_id": "GlobalId",
            "name": "Name",
            "status": "Finding",
            "evidence": "Evidence / explanation",
          },
        )
