"""Iteration 1: terminal version of the IFC rule checker.

Checks one IFC model against the base rule set and prints a text report. This
is the interface of the first iteration.

The model and rule set are fixed below; change MODEL_PATH to check another
model. Run with: pixi run terminal
"""
from pathlib import Path

import ifcopenshell

from checker import check_model, load_rules, model_info

ARTIFACT_DIR = Path(__file__).parent
MODEL_PATH = ARTIFACT_DIR.parent / "models" / "model3.ifc"
RULES_PATH = ARTIFACT_DIR / "rules.json"

# Number of entities listed per rule as examples of what needs attention.
EXAMPLES_PER_RULE = 3


def print_report(results):
  """Print the outcome of every rule, with a few entities that did not pass."""
  for result in results:
    print()
    print(f"{result['id']} - {result['label']}")
    print(
      f"{result['status']}: {result['passed']}/{result['total']} "
      "entities satisfy the condition"
    )

    failed = [element for element in result["elements"] if element["status"] != "Passed"]
    if failed:
      print("Examples needing attention:")
      # IFC instance | entity type | GlobalId | name | finding and evidence
      for element in failed[:EXAMPLES_PER_RULE]:
        print(
          f" - #{element['step_id']} | {element['type']} | "
          f"{element['global_id']} | "
          f"{element['name']} | {element['status']}: {element['evidence']}"
        )


def main():
  """Load the model and the rules, print the model information and the report."""
  model = ifcopenshell.open(MODEL_PATH)
  rules = load_rules(RULES_PATH)
  info = model_info(model)

  print(f"Schema version: {info['schema']}")
  print(f"Number of elements: {info['elements']}")
  print(f"Number of relationships: {info['relationships']}")
  print_report(check_model(model, rules))


if __name__ == "__main__":
  main()
