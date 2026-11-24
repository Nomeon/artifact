import unittest
from pathlib import Path
from unittest.mock import patch

import ifcopenshell

from main import check_model, has_value, load_rules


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
    self.assertTrue(all("shared by 2" in row["evidence"] for row in result["elements"] if not row["passed"]))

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
    with patch("main.get_psets", return_value={"Pset_BeamCommon": {"id": 1, "Status": [""]}}):
      self.assertEqual(self.check("LIFE-01")["status"], "Failed")
    with patch("main.get_psets", return_value={"Lifecycle": {"Revision": "A"}}):
      result = self.check("LIFE-01")
      self.assertEqual(result["status"], "Passed")
      self.assertEqual(result["elements"][0]["evidence"], "Lifecycle.Revision = A")

  def test_extraction_errors_are_not_missing_data(self):
    self.entity()
    with patch("main.get_psets", side_effect=RuntimeError("Cannot read properties")):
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


if __name__ == "__main__":
  unittest.main()
