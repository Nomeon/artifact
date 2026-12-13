# IFC rule checker — refined prototype

This master's thesis prototype uses twelve configurable rules to identify
information gaps in Industry Foundation Classes (IFC) models. The Streamlit
interface lets you compare models, review findings by readiness dimension
and inspect the evidence for individual entities.

## Run the checker

Install [Pixi](https://pixi.sh/) and run these commands from the repository
root. The prototype uses cross-platform Python libraries and can be adapted
to run on Linux, Windows, and macOS. The supplied Pixi configuration and 
lockfile target 64-bit Linux (linux-64), which was used during development.

For Windows and macOS, adjust the platforms in `pixi.toml` and regenerate
the Pixi environment by running `pixi install` without the `--locked` flag.

```sh
pixi install --locked
pixi run gui --server.address=127.0.0.1
```

Open the local URL printed by Streamlit and select one or more `.ifc` files
under **IFC models**. **Comparison** shows the outcome of each rule for each
model. Open **Details** to inspect the entities behind a result.

For a text report using the same twelve rules, create a `models` directory
in the repository root, place your IFC file at `models/input.ifc` and run:

```sh
pixi run terminal
```

The research models and assessment results are confidential and excluded
from this repository. Reports can include names, identifiers and property
values from your model.

## Files and rule configuration

- `artifact/gui.py` provides the Streamlit interface.
- `artifact/terminal.py` prints a report for one local model.
- `artifact/checker.py` validates the rule configuration and evaluates the model.
- `artifact/rules.json` defines the twelve base rules.
- `pixi.toml` defines commands and dependencies. `pixi.lock` pins the environment.

In **Validation criteria**, download the base rule set, edit the JSON file
and upload it under **Custom rule set**. To change the defaults for both
interfaces, edit `artifact/rules.json` directly.

Copy an existing rule to keep its required fields. Give it a unique `id`,
set `target` to the IFC entity type and optionally list subtypes in `exclude`.
Use `attributes` with `has_any_attr` or `property_names` with
`has_property_named`. The other checks (`has_psets`, `has_material`,
`has_container`, `unique_global_id` and `has_length_unit`) need no extra lists.

## Thesis iterations

The publication tags identify two snapshots of the research software:

| Tag | Interface | Rules |
| --- | --- | ---: |
| `v0.1-initial` | Terminal | 5 |
| `v1.0-thesis` | Streamlit | 12 |

Use `git switch --detach v0.1-initial` or `git switch --detach v1.0-thesis`
to inspect a snapshot. Follow the README in that version to run it.
