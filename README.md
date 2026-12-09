# Thesis artifact

Artifact of the thesis: it checks IFC models against a configurable ruleset to show which information is present and which is missing.

## Where is what

| File | Role |
|---|---|
| `artifact/rules.json` | What is checked: the base rule set (12 rules). |
| `artifact/checker.py` | How it is checked: the shared rule engine. No printing, no interface. |
| `artifact/terminal.py` | Iteration 1: prints a text report for one fixed model. |
| `artifact/gui.py` | Iteration 2: web interface for several models, with an editable rule set. |
| `artifact/test_checker.py` | Tests of the rule engine. |
| `models/` | The IFC models used during development. |

Both iterations use the same engine and rule set; they differ in how the
results are reported.

## Running

Install [pixi](https://pixi.sh), then from this folder:

```
pixi run terminal   # iteration 1: report in the terminal
pixi run gui        # iteration 2: opens the interface in the browser
pixi run test       # tests of the rule engine
```

## Editing the rule set

In the interface, open "Validation criteria", download the base rule set, edit
it, and upload it as a custom rule set. Rules can be added, removed or
adjusted as long as they use one of these check types:

| `check` | Passes when | Extra field |
|---|---|---|
| `has_any_attr` | one of the listed attributes has a value | `attributes` |
| `has_property_named` | a property with one of the listed names has a value | `property_names` |
| `has_psets` | property information is linked to the entity | |
| `has_material` | a material is assigned to the entity or its type | |
| `has_container` | the entity is placed in a spatial container | |
| `unique_global_id` | the GlobalId occurs once in the file | |
| `has_length_unit` | the project declares a length unit | |

`target` is the IFC entity type a rule applies to; `exclude` optionally lists
subtypes to leave out. A new kind of check needs code in `checker.py`.
