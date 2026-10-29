import hashlib,io,json,tempfile,unittest,zipfile
from pathlib import Path
from polyforge.ledger import Ledger
from polyforge.artifacts import ArtifactStore
from polyforge.packages import Packages
class PackageTests(unittest.TestCase):
 def test_portable_raw_files_hashes_and_permissions_are_preserved(self):
  with tempfile.TemporaryDirectory() as temp:
   ledger=Ledger(Path(temp)/'db.sqlite3');store=ArtifactStore(ledger);content=b'original measurement bytes'
   source=store.put(content,'original.csv','text/csv',metadata={'permitted_uses':['research'],'nature':'synthetic'})
   derived=ledger.append('transform',{'value':2},[source['id']])
   result=Packages(ledger,store).operate('export_material_package',{'record_id':derived['id']})['result']
   self.assertEqual(result['permitted_uses'],['research'])
   with zipfile.ZipFile(io.BytesIO(store.read(result['package_artifact_id']))) as archive:
    manifest=json.loads(archive.read('manifest.json'));entry=manifest['files'][0]
    self.assertEqual(archive.read(entry['path']),content);self.assertEqual(entry['sha256'],hashlib.sha256(content).hexdigest())
    self.assertFalse(manifest['publication_or_release_authorized'])
