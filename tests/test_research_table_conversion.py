"""Source workbook conversion preserves claims and cached-formula provenance."""
import csv
import importlib.util
import io
from pathlib import Path
import unittest
import zipfile

SPEC=importlib.util.spec_from_file_location('research_tables',Path(__file__).resolve().parents[1]/'scripts/import-research-tables.py')
MODULE=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MODULE)


class ResearchTableConversionTests(unittest.TestCase):
    def workbook(self,extra='',row=''):
        header=['ID','Name','SMILES']+[f'field{i}' for i in range(3,18)]+['doi']
        strings='<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'+''.join('<si><t>'+s+'</t></si>' for s in header)+'</sst>'
        cells=''.join(f'<c r="{chr(65+i)}1" t="s"><v>{i}</v></c>' for i in range(19))
        sheet='<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row>'+cells+'</row><row>'+row+extra+'</row></sheetData></worksheet>'
        output=io.BytesIO()
        with zipfile.ZipFile(output,'w') as book:
            book.writestr('xl/sharedStrings.xml',strings);book.writestr('xl/worksheets/sheet1.xml',sheet)
        return output.getvalue()

    def test_formula_cache_is_preserved_and_never_recalculated(self):
        content=self.workbook(row='<c r="A2"><v>1</v></c>',extra='<c r="N2"><f>SUM(1,2)</f><v>999</v></c><c r="P2"><f>SUM(2,3)</f></c>')
        converted,receipt=MODULE.workbook_csv(content)
        rows=list(csv.reader(io.StringIO(converted.decode())))
        self.assertEqual(rows[1][13],'999');self.assertEqual(rows[1][15],'')
        self.assertEqual(receipt,[{'cell':'N2','formula':'SUM(1,2)','cached_value':'999','recalculated':False},
                                  {'cell':'P2','formula':'SUM(2,3)','cached_value':'','recalculated':False}])

    def test_unexpected_table_width_fails_instead_of_truncating_cells(self):
        with self.assertRaisesRegex(ValueError,'width'):
            MODULE.workbook_csv(self.workbook(extra='<c r="T2"><v>1</v></c>'))

    def test_missing_cells_and_explicit_zero_remain_distinct(self):
        converted,receipt=MODULE.workbook_csv(self.workbook(extra='<c r="N2"><v>0</v></c>'))
        rows=list(csv.reader(io.StringIO(converted.decode())))
        self.assertEqual(rows[1][13],'0');self.assertEqual(rows[1][14],'');self.assertEqual(receipt,[])


if __name__=='__main__':unittest.main()
