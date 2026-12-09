"""Shared rule engine of the IFC rule checker.

Reads a rule set (rules.json) and applies it to an IFC model. This file holds
the input, extraction and validation layers of the artifact. The results are 
made visible through two interfaces:

  terminal.py  iteration 1: text report in the terminal
  gui.py       iteration 2: web interface (Streamlit)
"""
import json
from collections import Counter

import ifcopenshell
import ifcopenshell.util.element

# Fields every rule must have.
REQUIRED_FIELDS = [
  "id", "label", "target", "check",
  "mbd_category", "dimension", "priority", "condition", "impact", "action",
]

# The implemented check types, each with the extra list it needs.
CHECK_PARAMETERS = {
  "has_any_attr": "attributes",
  "has_psets": None,
  "has_material": None,
  "has_container": None,
  "has_property_named": "property_names",
  "unique_global_id": None,
  "has_length_unit": None,
}


def validate_rules(rules):
  """Raise a ValueError that lists every problem making a rule set unusable."""
  if not rules or not isinstance(rules, list):
    raise ValueError("a rule set must be a non-empty list of rules")
  if not all(isinstance(rule, dict) for rule in rules):
    raise ValueError("every rule must be an object with named fields")

  problems = []
  for number, rule in enumerate(rules, start=1):
    name = rule.get("id", f"rule {number}")
    for field in REQUIRED_FIELDS:
      if field not in rule:
        problems.append(f"{name}: missing field '{field}'")

    # A rule can only use a check type that is implemented in check_element.
    check = rule.get("check")
    if check is not None and check not in CHECK_PARAMETERS:
      problems.append(f"{name}: unknown check type '{check}'")
    # Some check types need a list that says what to look for.
    parameter = CHECK_PARAMETERS.get(check)
    if parameter and not isinstance(rule.get(parameter), list):
      problems.append(f"{name}: check '{check}' needs a list '{parameter}'")

  # Results are looked up by rule id, so an id may occur only once.
  id_counts = Counter(rule.get("id") for rule in rules)
  for identifier, count in id_counts.items():
    if identifier is not None and count > 1:
      problems.append(f"{identifier}: id is used by {count} rules")

  if problems:
    raise ValueError("; ".join(problems))


def load_rules(file_path):
  """Read a rule set from a JSON file and make sure it is usable."""
  with open(file_path, "r") as rules_file:
    rules = json.load(rules_file)
  validate_rules(rules)
  return rules


def has_value(value):
  """Return True when an IFC value actually carries information."""
  # Text that is empty or only whitespace counts as missing.
  if isinstance(value, str):
    return bool(value.strip())
  # A list (for example an enumeration) counts when at least one item has a value.
  if isinstance(value, (list, tuple)):
    return any(has_value(item) for item in value)
  # Numbers and booleans always count, so 0 and False are valid values.
  return value is not None


def normalize(text):
  """Reduce a name to lowercase letters and digits, so 'Part_Number' equals 'partnumber'."""
  return "".join(char.lower() for char in text if char.isalnum())


def check_element(element, rule, identifier_counts=None):
  """Apply one rule to one IFC entity.

  Returns the finding ("Passed" or "Failed") and the evidence it is based on.
  """
  check = rule["check"]

  match check:
    # Passes when at least one of the listed attributes holds a value.
    case "has_any_attr":
      for attribute in rule["attributes"]:
        if has_value(getattr(element, attribute, None)):
          return "Passed", f"{attribute} = {getattr(element, attribute)}"
      return "Failed", f"No value found in {', '.join(rule['attributes'])}."

    # Passes when any property set is linked to the element or its type.
    case "has_psets":
      property_sets = ifcopenshell.util.element.get_psets(element)
      if property_sets:
        return "Passed", f"Property information: {', '.join(property_sets)}"
      return "Failed", "No associated property information found."

    # Passes when a material is assigned to the element or its type.
    case "has_material":
      material = ifcopenshell.util.element.get_material(element)
      if material is not None:
        return "Passed", f"Material assignment: {material}"
      # An assembly without its own material still fails, but the evidence
      # shows how many of its components do carry one. The information may be
      # linked to a different entity rather than missing.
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

    # Passes when the element is placed in a spatial container such as a
    # storey, directly or through the assembly it belongs to.
    case "has_container":
      container = ifcopenshell.util.element.get_container(element)
      if container is not None:
        return "Passed", f"Container: #{container.id()} {container.is_a()} ({container.Name})"
      return "Failed", "No spatial container found, including through parent relationships."

    # Passes when a property with one of the configured names holds a value.
    case "has_property_named":
      wanted_names = {normalize(name) for name in rule["property_names"]}
      property_sets = ifcopenshell.util.element.get_psets(element)

      # Collect every match, so the report shows which property caused the result.
      matches = []
      for property_set_name, properties in property_sets.items():
        for property_name, property_value in properties.items():
          # IfcOpenShell adds the property set's own id under "id"; it is not a property.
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

    # Passes when the GlobalId occurs once among the entities of this rule.
    case "unique_global_id":
      identifier = element.GlobalId
      if not has_value(identifier):
        return "Failed", "GlobalId is missing."
      count = identifier_counts[identifier]
      if count > 1:
        return "Failed", f"GlobalId {identifier} is shared by {count} entities in this file."
      return "Passed", f"GlobalId {identifier} occurs once in this file."

    # Passes when the project declares a unit for lengths.
    case "has_length_unit":
      assignment = element.UnitsInContext
      if assignment is not None:
        for unit in assignment.Units:
          # Not every kind of unit has a UnitType (a monetary unit has none).
          if getattr(unit, "UnitType", None) == "LENGTHUNIT":
            return "Passed", f"Project length unit: {unit}"
      return "Failed", "No project length unit declared in UnitsInContext."

    case _:
      raise ValueError(f"Unknown check type: {check}")


def model_info(model):
  """Return general information about a model for the report header."""
  return {
    "creator": str(model.header.file_name),
    "schema": model.schema,
    "elements": len(model.by_type("IfcElement")),
    "relationships": len(model.by_type("IfcRelationship")),
  }


def check_model(model, rules):
  """Apply every rule to a model and return one result per rule."""
  results = []

  for rule in rules:
    # Scope of the rule: all entities of the target type, minus excluded subtypes.
    elements = [
      element
      for element in model.by_type(rule["target"])
      if not any(element.is_a(entity_type) for entity_type in rule.get("exclude", []))
    ]
    # Uniqueness cannot be judged per entity, so the GlobalIds are counted first.
    identifier_counts = None
    if rule["check"] == "unique_global_id":
      identifier_counts = Counter(element.GlobalId for element in elements)

    checked_elements = []
    for element in elements:
      # An extraction failure is not evidence that information is missing.
      try:
        status, evidence = check_element(element, rule, identifier_counts)
      except RuntimeError as error:
        status = "Not assessed"
        evidence = f"Extraction failed ({type(error).__name__}): {error}"
      # One row per entity, with what is needed to find it back in the model.
      checked_elements.append({
        "step_id": element.id(),
        "type": element.is_a(),
        "global_id": getattr(element, "GlobalId", None),
        "name": getattr(element, "Name", None),
        "status": status,
        "evidence": evidence,
      })

    total = len(elements)
    status_counts = Counter(element["status"] for element in checked_elements)
    passed_count = status_counts["Passed"]
    percentage = None
    if total:
      percentage = round((passed_count / total) * 100, 1)

    # Outcome of the rule for the whole model. It describes how far the
    # condition is satisfied, not how serious a gap is.
    if not total or status_counts["Not assessed"]:
      outcome = "Not assessed"
    elif passed_count == total:
      outcome = "Passed"
    elif passed_count:
      outcome = "Partial"
    else:
      outcome = "Failed"

    results.append({
      "id": rule["id"],
      "label": rule["label"],
      "total": total,
      "passed": passed_count,
      "percentage": percentage,
      "status": outcome,
      "counts": dict(status_counts),
      "elements": checked_elements,
    })

  return results


def summarise_dimensions(results, rules):
  """Count the rule outcomes per readiness dimension."""
  summary = {}
  for result, rule in zip(results, rules):
    dimension = rule.get("dimension", "Unclassified")
    summary.setdefault(dimension, Counter())[result["status"]] += 1
  return summary
