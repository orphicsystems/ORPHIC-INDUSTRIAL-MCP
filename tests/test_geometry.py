import json,tempfile,unittest
from pathlib import Path
from polyforge.ledger import Ledger
from polyforge.artifacts import ArtifactStore
from polyforge.geometry import Geometry

class GeometryTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.ledger=Ledger(Path(self.temp.name)/'ledger.sqlite3')
  self.store=ArtifactStore(self.ledger);self.geometry=Geometry(self.ledger,self.store)
 def tearDown(self):self.temp.cleanup()
 def put(self,content):return self.store.put(content,'geometry.txt',metadata={'permitted_uses':['research'],'nature':'synthetic'})['id']
 def test_xyz_bounds_origin_and_original(self):
  content=b'2\nretained\nC 0 0 0\nO 1 2 -3\n';key=self.put(content)
  result=self.geometry.operate('import_geometry',{'artifact_id':key,'format':'xyz','unit':'angstrom'})
  self.assertEqual(result['result']['bounds'],{'min':[0,0,-3],'max':[1,2,0]})
  self.assertEqual(result['result']['elements'],['C','O']);self.assertEqual(result['result']['nature'],'synthetic')
  self.assertEqual(self.store.read(key),content)
 def test_obj_faces_and_bad_indices(self):
  key=self.put(b'v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
  result=self.geometry.operate('import_geometry',{'artifact_id':key,'format':'obj','unit':'mm'})
  self.assertEqual(result['result']['triangles'],[[0,1,2]])
  key=self.put(b'v 0 0 0\nf 1 2 3\n')
  with self.assertRaises(ValueError):self.geometry.operate('import_geometry',{'artifact_id':key,'format':'obj','unit':'mm'})
 def test_reject_nan_and_implicit_units(self):
  key=self.put(b'1\nlabel\nC nan 0 0\n')
  for unit in [None,'angstrom']:
   with self.assertRaises(ValueError):self.geometry.operate('import_geometry',{'artifact_id':key,'format':'xyz','unit':unit})
 def test_timed_preview_preserves_ps_units_and_refuses_missing_time(self):
  frames=[{'positions':[[0,0,0]],'time':0,'time_unit':'ps'},{'positions':[[1,0,0]],'time':2,'time_unit':'ps'}]
  key=self.put(json.dumps({'frames':frames,'unit':'nm'}).encode())
  result=self.geometry.operate('import_geometry',{'artifact_id':key,'format':'trajectory_json','unit':'nm'})
  self.assertEqual(result['result']['frames'][1]['time_s'],2e-12)
  del frames[1]['time'];key=self.put(json.dumps({'frames':frames}).encode())
  with self.assertRaises(ValueError):self.geometry.operate('import_geometry',{'artifact_id':key,'format':'trajectory_json','unit':'nm'})
