# IFC rule checker — initial prototype

This terminal prototype is the first iteration on assessing information 
gaps in Industry Foundation Classes (IFC) models.
It checks whether elements have identifying attributes, property sets,
materials, spatial containers and lifecycle information.

## Run the checker

Install [Pixi](https://pixi.sh/) or install the listed packages on your
favorite package manager. When using Pixi, use

```sh
pixi install --locked
```

and create a models folder in the root. Place your own IFC file at 
`models/input.ifc`, then run:

```sh
pixi run terminal
```

For each rule, the report shows the number and percentage of elements that
pass and up to three examples that fail. These examples include element names
and identifiers. The research models and their assessment results are
confidential and are excluded from this repository.

## Files and rule configuration

- `artifact/main.py` reads the IFC model, evaluates the rules and prints the report.
- `artifact/rules.json` defines the five checks. Edit this file and rerun the checker to change the criteria.
- `pixi.toml` defines the terminal command and dependencies (IfcOpenShell and Lark). `pixi.lock` pins the environment.

Each rule has an `id`, a `label`, a `target` IFC entity type and a `check`.
For `has_any_attr`, list the accepted attributes in `attributes`. For
`has_property_named`, list the accepted properties in `property_names`.
The other checks (`has_psets`, `has_material` and `has_container`) need no
additional fields.

## Thesis iterations

The publication tags identify two snapshots of the research software:

| Tag | Interface | Rules |
| --- | --- | ---: |
| `v0.1-initial` | Terminal | 5 |
| `v1.0-thesis` | Streamlit | 12 |

Use `git switch --detach v0.1-initial` or `git switch --detach v1.0-thesis`
to inspect a snapshot. Follow the README in that version to run it.
