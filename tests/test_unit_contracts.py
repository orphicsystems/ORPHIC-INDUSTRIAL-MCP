import unittest
from polyforge.science import convert_quantity,convert_process_quantity,normalize_observation
from polyforge.manufacturing import convert_value

class UnitContractTests(unittest.TestCase):
 def test_bar_pressure_conversion_is_consistent_across_import_and_learning(self):
  self.assertEqual(convert_quantity(475,'bar','MPa'),47.5)
  self.assertEqual(convert_value(475,'bar','MPa'),47.5)
  result=normalize_observation({'nature':'synthetic','channel':'synthetic_generator','property':'pressure','method_revision':'test/1','value':475,'unit':'bar','uncertainty':2})
  self.assertEqual(result['unit'],'MPa');self.assertEqual(result['value'],47.5);self.assertEqual(result['uncertainty'],.2)

 def test_temperature_uncertainty_and_step_do_not_receive_an_offset(self):
  self.assertAlmostEqual(convert_process_quantity(160,'C','K'),433.15)
  self.assertEqual(convert_process_quantity(5,'K','C',interval=True),5)
  self.assertEqual(convert_process_quantity(.2,'C','K',interval=True),.2)

 def test_rheology_and_density_units_share_the_manufacturing_contract(self):
  for value,source,target,expected in [(2500,'mPa*s','Pa*s',2.5),(1.2,'g/cm3','kg/m3',1200),(2,'cm','mm',20)]:
   self.assertAlmostEqual(convert_quantity(value,source,target),expected)
   self.assertAlmostEqual(convert_value(value,source,target),expected)
