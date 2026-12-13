"""Initial terminal-based prototype of the IFC rule checker.

Checks a single IFC model against five configurable validation rules.
For each rule, the terminal report shows the number and percentage of
elements that pass, followed by up to three examples that fail.
"""
import json

import ifcopenshell
import ifcopenshell.util.element


def load_rules(file_path):
  """Read the validation rules from a JSON file."""
  with open(file_path, "r") as f:
    return json.load(f)


def has_value(value):
  """Check whether a value is present and not an empty string."""
  return value is not None and value != ""


def normalize(text):
  """Ignore case, spaces and punctuation when comparing property names."""
  return "".join(char.lower() for char in text if char.isalnum())


def get_psets(element):
  """Retrieve the property sets associated with an element."""
  try:
    return ifcopenshell.util.element.get_psets(element)
  except Exception:
    # This prototype treats unavailable property information as missing.
    return {}


def check_element(element, rule):
  """Return whether an individual IFC element satisfies a rule."""
  check = rule["check"]

  match check:
    # At least one of the configured attributes must have a value.
    case "has_any_attr":
      for attribute in rule["attributes"]:
        if has_value(getattr(element, attribute, None)):
          return True
      return False

    # The element must have associated property information.
    case "has_psets":
      return bool(get_psets(element))

    # A material must be assigned to the element or its type.
    case "has_material":
      try:
        return ifcopenshell.util.element.get_material(element) is not None
      except Exception:
        return False

    # The element must belong to a spatial container.
    case "has_container":
      try:
        return ifcopenshell.util.element.get_container(element) is not None
      except Exception:
        return False

    # At least one configured property name must have a populated value.
    case "has_property_named":
      wanted = {normalize(name) for name in rule["property_names"]}
      psets = get_psets(element)

      for pset_name, props in psets.items():
        for prop_name, prop_value in props.items():
          # IfcOpenShell adds an internal identifier to each property set.
          if prop_name == "id":
            continue

          if normalize(prop_name) in wanted and has_value(prop_value):
            return True

      return False

    case _:
      raise ValueError(f"Unknown check type: {check}")


def check_model(model, rules):
  """Apply each validation rule and print its results to the terminal."""
  for rule in rules:
    # Each rule specifies the IFC entity type to assess.
    elements = model.by_type(rule["target"])

    total = len(elements)
    passed = 0
    failed_examples = []

    for element in elements:
      if check_element(element, rule):
        passed += 1
      elif len(failed_examples) < 3:
        # Limit the examples to keep the terminal report readable.
        failed_examples.append(element)

    percentage = round((passed / total) * 100, 1) if total else 0

    print()
    print(f"{rule['id']} - {rule['label']}")
    print(f"Passed: {passed}/{total} elements ({percentage}%)")

    if failed_examples:
      print("Examples missing this:")
      for element in failed_examples:
        print(
          f" - #{element.id()} | {element.is_a()} | "
          f"{getattr(element, 'GlobalId', None)} | "
          f"{getattr(element, 'Name', None)}"
        )


def main():
  """Load the model and rules, then print the assessment report."""
  model = ifcopenshell.open("models/input.ifc")
  rules = load_rules("artifact/rules.json")

  print(ifcopenshell.version)
  print(f"Schema version: {model.schema}")
  print(f"Number of elements: {len(model.by_type('IfcElement'))}")
  print(f"Number of relationships: {len(model.by_type('IfcRelationship'))}")

  check_model(model, rules)


if __name__ == "__main__":
  main()
