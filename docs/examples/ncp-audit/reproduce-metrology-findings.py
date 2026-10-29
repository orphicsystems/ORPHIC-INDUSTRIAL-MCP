"""Explicitly approved offline audit calls; no package bootstrap or installed dependency."""
from pathlib import Path
import hashlib, importlib, json, math, sys, tempfile, types
root=Path('/workspace/research/notations-control-protocol/source')
package_path=root/'instruments/measurement/metrology/src/instrument_chain'
pkg=types.ModuleType('instrument_chain');pkg.__path__=[str(package_path)]
sys.modules['instrument_chain']=pkg
from instrument_chain.manifest import load_assembly
from instrument_chain.observation import acquire_or_unavailable
from instrument_chain.digest import observation_digest
from instrument_chain.receiver import receive, replay
assembly_file=root/'instruments/measurement/metrology/declarations/assembly_v1.toml'
assembly=load_assembly(assembly_file)
nan_observation=acquire_or_unavailable(assembly=assembly,session_id='offline-audit',sequence=0,device_ticks=0,raw=float('nan'))
try: observation_digest(nan_observation);digest_error=None
except ValueError as exc:digest_error=type(exc).__name__
assert math.isnan(nan_observation.indicated)
assert nan_observation.quality.acquisition.value=='received'
assert nan_observation.quality.calibration.value=='applicable'
assert digest_error=='ValueError'
first=acquire_or_unavailable(assembly=assembly,session_id='offline-audit',sequence=1,device_ticks=1,raw=100.0)
changed=acquire_or_unavailable(assembly=assembly,session_id='offline-audit',sequence=1,device_ticks=1,raw=200.0)
assert first.observation_id==changed.observation_id and observation_digest(first)!=observation_digest(changed)
with tempfile.TemporaryDirectory(prefix='polyforge-ncp-repro-') as folder:
 path=Path(folder)/'observations.jsonl'
 receive(path,first);receive(path,changed);stored=replay(path)
 assert len(stored)==1 and stored[0]['raw']==100.0
 imported={str(Path(mod.__file__).relative_to(root)):hashlib.sha256(Path(mod.__file__).read_bytes()).hexdigest() for name,mod in sys.modules.items() if name.startswith('instrument_chain.') and getattr(mod,'__file__',None)}
 result={'schema':'polyforge.source-reproduction/0.1','upstream_commit':'861e29fa8f78e3f953991ca7f5f62790a3088df7','uploaded_zip_identity_confirmed':False,
 'execution':'reviewed_MIT_modules_only_no_package_initializer','imported_file_sha256':imported,
 'assembly_sha256':hashlib.sha256(assembly_file.read_bytes()).hexdigest(),
 'nan_input':{'indicated_is_nan':math.isnan(nan_observation.indicated),'acquisition':nan_observation.quality.acquisition.value,'calibration':nan_observation.quality.calibration.value,'later_digest_rejection':digest_error},
 'conflicting_retry':{'same_observation_id':True,'different_payload_digests':True,'exception_raised':False,'first_raw':100.0,'retry_raw':200.0,'retained_raw':stored[0]['raw'],'stored_rows':len(stored)},
 'network_used':False,'hardware_used':False,'polyforge_state_changed':False,'upstream_full_test_suite_run':False}
print(json.dumps(result,indent=2,sort_keys=True))
