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
    
def check_model(model, rules):
  for rule in rules:
    elements = model.by_type(rule["target"])
    
    total = len(elements)
    passed = 0
    failed_examples = []
    
    for element in elements:
      if check_element(element, rule):
        passed += 1
      elif len(failed_examples) < 3:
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
  model = load_model("models/gewoonhout1.ifc")
  rules = load_rules("artifact/rules.json")
  
  print(ifcopenshell.version)
  print(f"Creator: {model.header.file_name}")
  print(f"Schema version: {model.schema}")
  print(f"Number of elements: {len(model.by_type('IfcElement'))}")
  print(f"Number of relationships: {len(model.by_type('IfcRelationship'))}")
  
  check_model(model, rules)  

if __name__ == "__main__":
  main()