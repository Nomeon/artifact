import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from main import load_model, load_rules, check_model, model_info

RULES = load_rules(Path(__file__).parent / "rules.json")

COLUMNS = ["step_id", "type", "global_id", "name", "passed"]

@st.cache_data(show_spinner=False)
def analyse(name, data):
  with tempfile.NamedTemporaryFile(suffix=".ifc") as f:
    f.write(data)
    f.flush()
    model = load_model(f.name)
    results = check_model(model, RULES)
    for result in results:
      result["elements"] = pd.DataFrame(result["elements"], columns=COLUMNS)
    return model_info(model), results

st.set_page_config(page_title="IFC rule checker", layout="wide")
st.title("IFC rule checker")

uploads = st.file_uploader("IFC models", type="ifc", accept_multiple_files=True)
if not uploads:
  st.info("Select one or more IFC files to check them against the rules.")
  st.stop()

models = {}
progress = st.progress(0.0)
for i, upload in enumerate(uploads):
  progress.progress(i / len(uploads), text=f"Checking {upload.name} ({i + 1}/{len(uploads)})...")
  models[upload.name] = analyse(upload.name, upload.getvalue())
progress.empty()

st.header("Comparison")
comparison = pd.DataFrame(
  {name: [result["percentage"] for result in results] for name, (info, results) in models.items()},
  index=[f"{rule['id']} - {rule['label']}" for rule in RULES],
)
st.dataframe(
  comparison,
  column_config={
    name: st.column_config.ProgressColumn(name, min_value=0, max_value=100, format="%.1f%%")
    for name in models
  },
)

st.header("Details")
for tab, (name, (info, results)) in zip(st.tabs(list(models)), models.items()):
  with tab:
    schema, elements, relationships = st.columns(3)
    schema.metric("Schema version", info["schema"])
    elements.metric("Elements", info["elements"])
    relationships.metric("Relationships", info["relationships"])

    for result in results:
      title = f"{result['id']} - {result['label']}: {result['passed']}/{result['total']} ({result['percentage']}%)"
      with st.expander(title):
        table = result["elements"]
        key = f"{name}-{result['id']}"
        status_filter, type_filter = st.columns([1, 3])
        status = status_filter.radio("Show", ["Failed", "Passed", "All"], horizontal=True, key=f"{key}-status")
        types = type_filter.multiselect("Type", sorted(table["type"].unique()), key=f"{key}-type")

        if status != "All":
          table = table[table["passed"] == (status == "Passed")]
        if types:
          table = table[table["type"].isin(types)]

        st.caption(f"{len(table)} of {result['total']} elements")
        st.dataframe(table, hide_index=True)
