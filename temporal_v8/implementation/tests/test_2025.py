import unittest
import extension_2025 as x
class NewAnnual(unittest.TestCase):
 def test_geography(self):
  self.assertEqual(x.annual_geography('DelawareCounty, Pennsylvania; NewYork'),{'PENNSYLVANIA':['DELAWARE'],'NEW YORK':[]})
  self.assertEqual(x.annual_geography('Puerto Rico'),{})
  self.assertEqual(x.annual_geography('Washington County, Oregon'),{'OREGON':['WASHINGTON']})
 def test_new_years(self):
  for year,n in [(2024,622),(2025,426)]:
   cases,a=x.annual_reference(year,set(x.read(x.INPUT/'excluded_dates.json')))
   self.assertEqual(a['raw_workbook_rows'],n);self.assertTrue(a['annual_reporting_months_complete']);self.assertTrue(x.primary_adequate(x.cohort_stats(cases)));self.assertFalse(set(c['date'] for c in cases)&set(x.read(x.INPUT/'excluded_dates.json')))
   self.assertTrue(all(c['date'].startswith(str(year)) for c in cases))
   self.assertEqual(x.cohort_stats(cases)['by_class'],{2024:{'weather':72,'non_weather':198},2025:{'weather':59,'non_weather':152}}[year])
