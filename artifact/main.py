import json
from collections import Counter

import ifcopenshell
import ifcopenshell.util.element


def load_model(file_path):
  return ifcopenshell.open(file_path)


def load_rules(file_path):
  with open(file_path, "r") as rules_file:
    return json.load(rules_file)


def has_value(value):
  if isinstance(value, str):
    return bool(value.strip())
  if isinstance(value, (list, tuple)):
    return any(has_value(item) for item in value)
  return value is not None


def normalize(text):
  return "".join(char.lower() for char in text if char.isalnum())


def get_psets(element):
  return ifcopenshell.util.element.get_psets(element)


def check_element(element, rule, identifier_counts=None):
  check = rule["check"]

  match check:
    case "has_any_attr":
      for attribute in rule["attributes"]:
        if has_value(getattr(element, attribute, None)):
          return "Passed", f"{attribute} = {getattr(element, attribute)}"
      return "Failed", f"No value found in {', '.join(rule['attributes'])}."

    case "has_psets":
      property_sets = get_psets(element)
      if property_sets:
        return "Passed", f"Property information: {', '.join(property_sets)}"
      return "Failed", "No associated property information found."

    case "has_material":
      material = ifcopenshell.util.element.get_material(element)
      if material is not None:
        return "Passed", f"Material assignment: {material}"
      if element.is_a("IfcElementAssembly"):
        children = ifcopenshell.util.element.get_decomposition(element)
        material_count = sum(
          ifcopenshell.util.element.get_material(child) is not None
          for child in children
        )
        evidence = (
          f"No assembly material; material found on "
          f"{material_count}/{len(children)} descendant components."
        )
        return "Failed", evidence
      return "Failed", "No material assignment found on the element or its type."

    case "has_container":
      container = ifcopenshell.util.element.get_container(element)
      if container is not None:
        return "Passed", f"Container: #{container.id()} {container.is_a()} ({container.Name})"
      return "Failed", "No spatial container found, including through parent relationships."

    case "has_property_named":
      wanted_names = {normalize(name) for name in rule["property_names"]}
      property_sets = get_psets(element)

      matches = []
      for property_set_name, properties in property_sets.items():
        for property_name, property_value in properties.items():
          if property_name == "id":
            continue

          if normalize(property_name) in wanted_names and has_value(property_value):
            matches.append(f"{property_set_name}.{property_name} = {property_value}")

      if matches:
        return "Passed", "; ".join(matches)
      return "Failed", (
        "No populated property matched the configured names "
        "in element/type property information."
      )

    case "unique_global_id":
      identifier = element.GlobalId
      if not has_value(identifier):
        return "Failed", "GlobalId is missing."
      count = identifier_counts[identifier]
      if count > 1:
        return "Failed", f"GlobalId {identifier} is shared by {count} entities in this file."
      return "Passed", f"GlobalId {identifier} occurs once in this file."

    case "has_length_unit":
      assignment = element.UnitsInContext
      if assignment is not None:
        for unit in assignment.Units:
          if getattr(unit, "UnitType", None) == "LENGTHUNIT":
            return "Passed", f"Project length unit: {unit}"
      return "Failed", "No project length unit declared in UnitsInContext."

    case _:
      raise ValueError(f"Unknown check type: {check}")


def model_info(model):
  return {
    "creator": str(model.header.file_name),
    "schema": model.schema,
    "elements": len(model.by_type("IfcElement")),
    "relationships": len(model.by_type("IfcRelationship")),
  }


def check_model(model, rules):
  results = []

  for rule in rules:
    elements = [
      element
      for element in model.by_type(rule["target"])
      if not any(element.is_a(entity_type) for entity_type in rule.get("exclude", []))
    ]
    identifier_counts = None
    if rule["check"] == "unique_global_id":
      identifier_counts = Counter(element.GlobalId for element in elements)

    total = len(elements)
    passed_count = 0
    checked_elements = []

    for element in elements:
      # An extraction failure is not evidence that information is missing.
      try:
        status, evidence = check_element(element, rule, identifier_counts)
      except RuntimeError as error:
        status = "Not assessed"
        evidence = f"Extraction failed ({type(error).__name__}): {error}"
      passed = status == "Passed"
      passed_count += passed
      checked_elements.append({
        "step_id": element.id(),
        "type": element.is_a(),
        "global_id": getattr(element, "GlobalId", None),
        "name": getattr(element, "Name", None),
        "passed": passed,
        "status": status,
        "evidence": evidence,
      })

    percentage = None
    if total:
      percentage = round((passed_count / total) * 100, 1)
    status_counts = Counter(element["status"] for element in checked_elements)
    if not total or status_counts["Not assessed"]:
      status = "Not assessed"
    elif passed_count == total:
      status = "Passed"
    elif passed_count:
      status = "Partial"
    else:
      status = "Failed"

    results.append({
      "id": rule["id"],
      "label": rule["label"],
      "total": total,
      "passed": passed_count,
      "percentage": percentage,
      "status": status,
      "counts": dict(status_counts),
      "elements": checked_elements,
    })

  return results


def summarise_dimensions(results, rules):
  summary = {}
  for result, rule in zip(results, rules):
    dimension = rule.get("dimension", "Unclassified")
    summary.setdefault(dimension, Counter())[result["status"]] += 1
  return summary


def print_report(results):
  for result in results:
    print()
    print(f"{result['id']} - {result['label']}")
    print(
      f"{result['status']}: {result['passed']}/{result['total']} "
      "entities satisfy the condition"
    )

    failed = [element for element in result["elements"] if not element["passed"]]
    if failed:
      print("Examples needing attention:")
      for element in failed[:3]:
        print(
          f" - #{element['step_id']} | {element['type']} | "
          f"{element['global_id']} | "
          f"{element['name']} | {element['status']}: {element['evidence']}"
        )


def main():
  model = load_model("models/severfield1.ifc")
  rules = load_rules("artifact/rules.json")
  info = model_info(model)

  print(ifcopenshell.version)
  print(f"Creator: {info['creator']}")
  print(f"Schema version: {info['schema']}")
  print(f"Number of elements: {info['elements']}")
  print(f"Number of relationships: {info['relationships']}")

  print_report(check_model(model, rules))


if __name__ == "__main__":
  main()
