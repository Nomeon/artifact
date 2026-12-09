import unittest
from pathlib import Path
from unittest.mock import patch

import ifcopenshell

from checker import check_model, has_value, load_rules, summarise_dimensions, validate_rules


RULES = load_rules(Path(__file__).with_name("rules.json"))


class RuleTests(unittest.TestCase):
  def setUp(self):
    self.model = ifcopenshell.file(schema="IFC4")

  def entity(self, entity_type="IfcBeam", **attributes):
    return self.model.create_entity(entity_type, GlobalId=ifcopenshell.guid.new(), **attributes)

  def check(self, rule_id):
    rule = next(rule for rule in RULES if rule["id"] == rule_id)
    return check_model(self.model, [rule])[0]

  def test_empty_values_and_valid_zero_false(self):
    for value in [None, "", " \t", [], [""], [None, [" "]], ()]:
      with self.subTest(value=value):
        self.assertFalse(has_value(value))
    for value in [0, False, "NEW", ["", "NEW"], [0], [False]]:
      with self.subTest(value=value):
        self.assertTrue(has_value(value))

  def test_all_duplicate_members_are_reported_across_root_types(self):
    beam = self.entity()
    self.entity("IfcPropertySet", Name="Properties").GlobalId = beam.GlobalId
    self.entity()
    result = self.check("ID-02")
    self.assertEqual(result["status"], "Partial")
    self.assertEqual(result["counts"], {"Failed": 2, "Passed": 1})
    self.assertTrue(all("shared by 2" in row["evidence"] for row in result["elements"] if row["status"] != "Passed"))

  def test_missing_global_id_fails(self):
    self.model.create_entity("IfcBeam")
    self.assertEqual(self.check("ID-02")["status"], "Failed")

  def test_rule_summary_tracks_coverage(self):
    beam = self.entity(Name="Beam")
    self.assertEqual(self.check("ID-01")["status"], "Passed")
    self.entity()
    result = self.check("ID-01")
    self.assertEqual(result["status"], "Partial")
    self.assertEqual(result["counts"], {"Passed": 1, "Failed": 1})
    beam.Name = None
    self.assertEqual(self.check("ID-01")["status"], "Failed")

  def test_project_length_unit(self):
    project = self.entity("IfcProject")
    self.assertEqual(self.check("UNIT-01")["status"], "Failed")
    area = self.model.create_entity("IfcSIUnit", UnitType="AREAUNIT", Name="SQUARE_METRE")
    assignment = self.model.create_entity("IfcUnitAssignment", Units=[area])
    project.UnitsInContext = assignment
    self.assertEqual(self.check("UNIT-01")["status"], "Failed")
    length = self.model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE")
    assignment.Units = [area, length]
    self.assertEqual(self.check("UNIT-01")["status"], "Passed")

  def test_no_applicable_entities_is_not_a_failure(self):
    result = self.check("UNIT-01")
    self.assertEqual(result["status"], "Not assessed")
    self.assertIsNone(result["percentage"])

  def test_lifecycle_evidence_and_empty_enumeration(self):
    self.entity()
    with patch("ifcopenshell.util.element.get_psets", return_value={"Lifecycle": {"id": 1, "Revision": [""]}}):
      self.assertEqual(self.check("LIFE-01")["status"], "Failed")
    with patch("ifcopenshell.util.element.get_psets", return_value={"Lifecycle": {"Revision": "A"}}):
      result = self.check("LIFE-01")
      self.assertEqual(result["status"], "Passed")
      self.assertEqual(result["elements"][0]["evidence"], "Lifecycle.Revision = A")

  def test_extraction_errors_are_not_missing_data(self):
    self.entity()
    with patch("ifcopenshell.util.element.get_psets", side_effect=RuntimeError("Cannot read properties")):
      result = self.check("DATA-01")
    self.assertEqual(result["status"], "Not assessed")
    self.assertIn("Extraction failed", result["elements"][0]["evidence"])

  def test_unknown_check_type_raises(self):
    self.entity()
    rule = {"id": "UNKNOWN", "target": "IfcElement", "check": "unknown"}
    with self.assertRaisesRegex(ValueError, "Unknown check type: unknown"):
      check_model(self.model, [rule])

  def test_material_on_children_does_not_pass_the_assembly(self):
    assembly = self.entity("IfcElementAssembly")
    child = self.entity()
    self.model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), RelatingObject=assembly, RelatedObjects=[child])
    material = self.model.create_entity("IfcMaterial", Name="Steel")
    self.model.create_entity("IfcRelAssociatesMaterial", GlobalId=ifcopenshell.guid.new(), RelatedObjects=[child], RelatingMaterial=material)
    result = self.check("MAT-01")
    self.assertEqual(result["status"], "Partial")
    self.assertEqual(result["counts"], {"Failed": 1, "Passed": 1})
    row = next(row for row in result["elements"] if row["type"] == "IfcElementAssembly")
    self.assertIn("1/1 descendant components", row["evidence"])

  def test_material_rule_excludes_features(self):
    self.entity("IfcOpeningElement")
    self.entity()
    self.assertEqual(self.check("MAT-01")["total"], 1)

  def test_unusable_rule_set_lists_every_problem(self):
    rule = dict(RULES[0])
    del rule["label"], rule["attributes"]
    unknown = dict(RULES[1], check="unknown")
    with self.assertRaises(ValueError) as raised:
      validate_rules([rule, unknown, RULES[1]])
    message = str(raised.exception)
    for problem in ["missing field 'label'", "needs a list 'attributes'", "unknown check type 'unknown'", "ID-02: id is used by 2 rules"]:
      with self.subTest(problem=problem):
        self.assertIn(problem, message)
    for rules in [[], {}, ["ID-01"]]:
      with self.subTest(rules=rules):
        self.assertRaises(ValueError, validate_rules, rules)

  def test_dimension_summary_counts_statuses(self):
    rules = [{"dimension": "A"}, {"dimension": "A"}, {"dimension": "A"}, {"dimension": "B"}, {}]
    statuses = ["Passed", "Passed", "Failed", "Not assessed", "Partial"]
    results = [{"status": status} for status in statuses]
    self.assertEqual(summarise_dimensions(results, rules), {
      "A": {"Passed": 2, "Failed": 1},
      "B": {"Not assessed": 1},
      "Unclassified": {"Partial": 1},
    })


class RulesetTests(unittest.TestCase):
  """One complete model passes every rule; removing one item fails its rule."""

  def setUp(self):
    self.model = ifcopenshell.file(schema="IFC4")
    unit = self.model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE")
    self.project = self.root("IfcProject", UnitsInContext=self.model.create_entity("IfcUnitAssignment", Units=[unit]))
    storey = self.root("IfcBuildingStorey")
    shape = self.model.create_entity("IfcProductDefinitionShape", Representations=[
      self.model.create_entity(
        "IfcShapeRepresentation",
        ContextOfItems=self.model.create_entity(
          "IfcGeometricRepresentationContext",
          CoordinateSpaceDimension=3,
          WorldCoordinateSystem=self.model.create_entity(
            "IfcAxis2Placement3D",
            Location=self.model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0)),
          ),
        ),
        Items=[self.model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0))],
      ),
    ])
    self.beam = self.root("IfcBeam", Name="Beam", Representation=shape)
    self.plate = self.root("IfcPlate", Name="Plate", Representation=shape)
    self.weld = self.root("IfcFastener", Name="Weld", Representation=shape)
    self.elements = [self.beam, self.plate, self.weld]

    self.containment = self.root("IfcRelContainedInSpatialStructure", RelatingStructure=storey, RelatedElements=self.elements)
    self.material = self.root("IfcRelAssociatesMaterial", RelatedObjects=self.elements, RelatingMaterial=self.model.create_entity("IfcMaterial", Name="S355"))
    self.connection = self.root(
      "IfcRelConnectsWithRealizingElements",
      RelatingElement=self.beam, RelatedElement=self.plate, RealizingElements=[self.weld],
    )
    self.properties = {}
    for name, value in {
      "PartNumber": "P-1", "Revision": "A", "SerialNumber": "SN-1",
    }.items():
      self.properties[name] = self.model.create_entity("IfcPropertySingleValue", Name=name, NominalValue=self.model.create_entity("IfcLabel", value))
    self.pset = self.root("IfcPropertySet", Name="Custom", HasProperties=list(self.properties.values()))
    self.pset_link = self.root("IfcRelDefinesByProperties", RelatedObjects=self.elements, RelatingPropertyDefinition=self.pset)
    self.weld_type = self.model.create_entity("IfcPropertySingleValue", Name="Type1", NominalValue=self.model.create_entity("IfcLabel", "FILLET"))
    weld_pset = self.root("IfcPropertySet", Name="Pset_FastenerWeld", HasProperties=[self.weld_type])
    self.weld_link = self.root("IfcRelDefinesByProperties", RelatedObjects=[self.weld], RelatingPropertyDefinition=weld_pset)

  def root(self, entity_type, **attributes):
    return self.model.create_entity(entity_type, GlobalId=ifcopenshell.guid.new(), **attributes)

  def failing_rules(self):
    return {result["id"] for result in check_model(self.model, RULES) if result["status"] != "Passed"}

  def failed_elements(self, rule_id):
    result = next(result for result in check_model(self.model, RULES) if result["id"] == rule_id)
    return {row["step_id"] for row in result["elements"] if row["status"] == "Failed"}

  def test_complete_model_passes_all_rules(self):
    self.assertEqual(len(RULES), 12)
    self.assertEqual(self.failing_rules(), set())

  def test_rules_have_classification_fields(self):
    for rule in RULES:
      with self.subTest(rule=rule["id"]):
        self.assertTrue(rule["mbd_category"])
        self.assertTrue(rule["dimension"])
        self.assertIn(rule["priority"], ["Essential", "Optional"])

  def test_id_01_missing_name(self):
    self.beam.Name = None
    self.assertEqual(self.failing_rules(), {"ID-01"})

  def test_id_01_tag_is_not_descriptive(self):
    self.beam.Name = None
    self.beam.Tag = "S355J2+N"
    self.assertEqual(self.failed_elements("ID-01"), {self.beam.id()})

  def test_id_02_duplicate_global_id(self):
    self.plate.GlobalId = self.beam.GlobalId
    self.assertEqual(self.failing_rules(), {"ID-02"})

  def test_id_03_missing_part_number(self):
    self.properties["PartNumber"].NominalValue = None
    self.assertEqual(self.failing_rules(), {"ID-03"})

  def test_geo_01_missing_representation(self):
    self.beam.Representation = None
    self.assertEqual(self.failing_rules(), {"GEO-01"})

  def test_data_01_missing_properties(self):
    self.pset_link.RelatedObjects = [self.plate, self.weld]
    self.assertEqual(self.failed_elements("DATA-01"), {self.beam.id()})

  def test_mat_01_missing_material(self):
    self.material.RelatedObjects = [self.plate, self.weld]
    self.assertEqual(self.failing_rules(), {"MAT-01"})
    self.assertEqual(self.failed_elements("MAT-01"), {self.beam.id()})

  def test_pmi_01_missing_weld_type(self):
    self.weld_type.NominalValue = None
    self.assertEqual(self.failing_rules(), {"PMI-01"})

  def test_pmi_01_not_assessed_without_fasteners(self):
    self.model.remove(self.weld)
    result = next(result for result in check_model(self.model, RULES) if result["id"] == "PMI-01")
    self.assertEqual(result["status"], "Not assessed")

  def test_rel_01_missing_container(self):
    self.containment.RelatedElements = [self.plate, self.weld]
    self.assertEqual(self.failing_rules(), {"REL-01"})
    self.assertEqual(self.failed_elements("REL-01"), {self.beam.id()})

  def test_rel_02_missing_connection(self):
    self.model.remove(self.connection)
    self.assertEqual(self.failing_rules(), {"REL-02"})

  def test_rel_02_each_connection_role_passes(self):
    self.assertTrue(self.beam.ConnectedTo)
    self.assertTrue(self.plate.ConnectedFrom)
    self.assertTrue(self.weld.IsConnectionRealization)
    self.assertEqual(self.failed_elements("REL-02"), set())

  def test_life_01_missing_revision(self):
    self.properties["Revision"].NominalValue = None
    self.assertEqual(self.failing_rules(), {"LIFE-01"})

  def test_life_01_construction_status_is_not_approval(self):
    self.properties["Revision"].Name = "Status"
    self.assertEqual(self.failing_rules(), {"LIFE-01"})

  def test_life_02_missing_asset_information(self):
    self.properties["SerialNumber"].NominalValue = None
    self.assertEqual(self.failing_rules(), {"LIFE-02"})

  def test_unit_01_missing_length_unit(self):
    self.project.UnitsInContext = None
    self.assertEqual(self.failing_rules(), {"UNIT-01"})

  def test_assemblies_and_features_are_out_of_scope(self):
    assembly = self.root("IfcElementAssembly", Name="Assembly")
    opening = self.root("IfcOpeningElement", Name="Opening")
    out_of_scope = {
      "GEO-01": {assembly.id(), opening.id()},
      "REL-02": {assembly.id(), opening.id()},
      "ID-03": {opening.id()},
      "LIFE-01": {opening.id()},
      "LIFE-02": {opening.id()},
    }
    for result in check_model(self.model, RULES):
      if result["id"] in out_of_scope:
        with self.subTest(rule=result["id"]):
          assessed = {row["step_id"] for row in result["elements"]}
          self.assertFalse(assessed & out_of_scope[result["id"]])


if __name__ == "__main__":
  unittest.main()
