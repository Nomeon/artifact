import json
import ifcopenshell
import ifcopenshell.util.element

def load_model(file_path):
  return ifcopenshell.open(file_path)

def load_rules(file_path):
  with open(file_path, "r") as f:
    return json.load(f)
  
def has_value(value):
  return value is not None and value != ""

def normalize(text):
    return "".join(char.lower() for char in text if char.isalnum())

def get_psets(element):
  try:
    return ifcopenshell.util.element.get_psets(element)
  except Exception:
    return {}
  
def check_element(element, rule):
  check = rule["check"]
  
  match check:
    case "has_any_attr":
      for attribute in rule["attributes"]:
        if has_value(getattr(element, attribute, None)):
          return True
      return False
    
    case "has_psets":
      return bool(get_psets(element))
  
    case "has_material":
      try:
        return ifcopenshell.util.element.get_material(element) is not None
      except Exception:
        return False
      
    case "has_container":
      try:
        return ifcopenshell.util.element.get_container(element) is not None
      except Exception:
        return False
  
    case "has_property_named":
      wanted = {normalize(name) for name in rule["property_names"]}
      psets = get_psets(element)
      
      for pset_name, props in psets.items():
        for prop_name, prop_value in props.items():
          if prop_name == "id":
            continue
          
          if normalize(prop_name) in wanted and has_value(prop_value):
            return True

      return False
    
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
    elements = model.by_type(rule["target"])

    total = len(elements)
    passed = 0
    checked = []

    for element in elements:
      ok = check_element(element, rule)
      passed += ok
      checked.append({
        "step_id": element.id(),
        "type": element.is_a(),
        "global_id": getattr(element, "GlobalId", None),
        "name": getattr(element, "Name", None),
        "passed": ok,
      })

    percentage = round((passed / total) * 100, 1) if total else 0

    results.append({
      "id": rule["id"],
      "label": rule["label"],
      "total": total,
      "passed": passed,
      "percentage": percentage,
      "elements": checked,
    })

  return results

def print_report(results):
  for result in results:
    print()
    print(f"{result['id']} - {result['label']}")
    print(f"Passed: {result['passed']}/{result['total']} elements ({result['percentage']}%)")

    failed = [element for element in result["elements"] if not element["passed"]]
    if failed:
      print("Examples missing this:")
      for element in failed[:3]:
        print(
          f" - #{element['step_id']} | {element['type']} | "
          f"{element['global_id']} | "
          f"{element['name']}"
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