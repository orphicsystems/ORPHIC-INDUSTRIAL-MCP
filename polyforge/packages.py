"""Portable retained-evidence bundles; exports do not grant a release or rights."""
from io import BytesIO
import json
import zipfile

OPERATIONS=frozenset({'export_material_package'})

class Packages:
 def __init__(self,ledger,artifacts):self.ledger=ledger;self.artifacts=artifacts
 def operate(self,operation,data):
  if operation!='export_material_package' or not isinstance(data,dict):raise ValueError('Unsupported package request')
  key=data.get('record_id');package=self.ledger.package(key)
  if not package['integrity']['valid']:raise ValueError('Cannot package a corrupt ledger')
  sources=[r for r in package['records'] if r['kind']=='evidence_artifact']
  purpose=data.get('requested_use','research')
  if not isinstance(purpose,str) or not purpose:raise ValueError('Explicit package purpose required')
  for source in sources:self.artifacts.require_use(source['id'],purpose)
  if sum(r['payload']['size_bytes'] for r in sources)>128*1024*1024:raise ValueError('Package exceeds the 128 MiB source budget; split the scope')
  manifest={'schema':'polyforge.transfer_bundle/0.1','root':key,'records':package['records'],'files':[],
            'qualification':package['qualification'],'publication_or_release_authorized':False}
  output=BytesIO()
  with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as archive:
   written=set()
   for record in sources:
    content=self.artifacts.read(record['id']);path='artifacts/'+record['payload']['sha256']
    if path not in written:archive.writestr(path,content);written.add(path)
    manifest['files'].append({'artifact_id':record['id'],'path':path,'sha256':record['payload']['sha256'],
                              'filename':record['payload']['filename'],'size_bytes':len(content),
                              'permitted_uses':record['payload'].get('permitted_uses',[])})
   archive.writestr('manifest.json',json.dumps(manifest,sort_keys=True,allow_nan=False,indent=2))
  parent=self.ledger.get(key)
  blob=self.artifacts.put(output.getvalue(),'polyforge-evidence-package.zip','application/zip',[key],
                          {'permitted_uses':[purpose],
                           'nature':parent['payload'].get('nature') if parent['payload'].get('nature') in {'physical','reported','synthetic','simulation','prediction'} else 'reported',
                           'capture_channel':'transformation'})
  result={'root':key,'package_artifact_id':blob['id'],'record_count':len(package['records']),
          'artifact_count':len(sources),'qualification':package['qualification'],
          'permitted_uses':blob['payload']['permitted_uses'],'download_path':'/api/artifacts/'+blob['id']+'/content'}
  record=self.ledger.append('package_export',result,[key,blob['id']])
  return {'result':record['payload'],'record':record}
