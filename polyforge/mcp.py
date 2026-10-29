"""MCP stdio bridge to the authoritative POLYFORGE operation service.

Only named API operations are exposed; no tool executes arbitrary shell text.
"""
import json
import os
import re
import sys
from urllib.parse import urlsplit,quote
from urllib.request import Request,urlopen,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError,URLError

from .json_input import loads_finite_json
from . import __version__

MAX_MESSAGE=4*1024*1024
ALIASES={
 'ingest_measurements':'ingest_measurement_csv',
 'derive_properties':'derive_curve_features',
}
SPECIAL={
 'register_record_revision':'Retain a registered POLYFORGE record contract through the shared service; this creates no external commitment or machine action.',
 'register_grade_or_lot':'Register a commercial grade or actual lot with its required ancestry.',
 'record_execution':'Retain an actual execution attempt; this does not actuate equipment.',
 'submit_computation':'Queue a registered operation and return its durable attempt ID.',
 'read_job':'Read the current outcome and retained result of a computational job.',
 'export_material_package':'Export an exact record and its complete evidence ancestry.',
 'compile_workflow':'Compile a dependency graph and explicit result bindings.',
 'run_workflow':'Submit a compiled dependency plan as a distinct attempt.',
 'read_workflow':'Inspect a dependency run and its node outcomes.',
 'checkpoint_workflow':'Retain a quiescent workflow and exact completed-node bindings.',
 'resume_workflow':'Resume remaining nodes of the same frozen plan from a verified checkpoint.',
}
REQUIRED={
 'register_record_revision':['kind','data'],
 'search_evidence':['query'],'resolve_definition':[],
 'validate_formulation':['basis','ingredients'],'compile_campaign':[],
 'register_grade_or_lot':['kind','data'],'record_execution':['data'],
 'submit_computation':['operation','input'],'read_job':['job_id'],
 'export_material_package':['record_id'],'compile_workflow':['name','nodes'],
 'run_workflow':['plan_id'],'read_workflow':['run_id'],
 'checkpoint_workflow':['run_id'],'resume_workflow':['checkpoint_id'],
 'describe_polymer':['psmiles'],'analyze_structure':['smiles'],
 'import_geometry':['artifact_id','format','unit'],
}


class _NoRedirect(HTTPRedirectHandler):
 def redirect_request(self,request,fp,code,msg,headers,newurl):return None


class API:
 def __init__(self,endpoint,token=None):
  parsed=urlsplit(endpoint)
  if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
   raise ValueError('MCP endpoint must be HTTP(S) without inline credentials/query/fragment')
  self.endpoint=endpoint.rstrip('/')
  self._token=token if token is not None else os.environ.get('POLYFORGE_API_TOKEN')
  if self._token is not None:
   if not isinstance(self._token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{32,256}',self._token):raise ValueError('Invalid workspace credential configuration')
   if parsed.scheme!='https' and parsed.hostname not in {'localhost','127.0.0.1','::1'}:raise ValueError('Workspace credentials require HTTPS or loopback transport')
  self._opener=build_opener(_NoRedirect) if self._token is not None else None
 def call(self,path,data=None):
  headers={'Content-Type':'application/json'} if data is not None else {}
  if self._token is not None:headers['Authorization']='Bearer '+self._token
  request=Request(self.endpoint+path,data=json.dumps(data,allow_nan=False).encode() if data is not None else None,
                  headers=headers)
  try:
   with (self._opener.open(request,timeout=180) if self._opener else urlopen(request,timeout=180)) as response:
    raw=response.read(32*1024*1024+1)
  except HTTPError as exc:
   try:message=json.loads(exc.read(1024*1024)).get('error',str(exc.code))
   except ValueError:message=f'API request failed: {exc.code}'
   raise ValueError(message) from exc
  except URLError as exc:raise ValueError('POLYFORGE backend unavailable; start the configured local service') from exc
  if len(raw)>32*1024*1024:raise ValueError('API response exceeds MCP projection limit; download artifacts through their file endpoint')
  return json.loads(raw)


class Bridge:
 def __init__(self,endpoint='http://127.0.0.1:8080'):
  self.api=API(endpoint);self.operations=None
 def tools(self):
  self.operations=set(self.api.call('/api/capabilities')['operations'])
  names=self.operations | set(SPECIAL) | set(ALIASES)
  return [{'name':'materials.'+name,
           'description':SPECIAL.get(name,'Execute the registered POLYFORGE '+name.replace('_',' ')+' operation; retain source and outcome context.'),
           'inputSchema':{'type':'object','properties':{},'required':REQUIRED.get(name,[]),'additionalProperties':True}}
          for name in sorted(names)]
 def invoke(self,name,args):
  if not isinstance(name,str) or not name.startswith('materials.') or not isinstance(args,dict):raise ValueError('Named materials tool and object arguments required')
  operation=name[len('materials.'):]
  if self.operations is None:self.tools()
  if operation=='register_record_revision':
   if set(args)-{'kind','data','parents'} or not isinstance(args.get('kind'),str) or not isinstance(args.get('data'),dict):raise ValueError('A registered kind and record-data object are required')
   return self.api.call('/api/records',args)
  if operation=='register_grade_or_lot':
   if args.get('kind') not in ('grade','lot'):raise ValueError('Only grade or lot registration is supported')
   return self.api.call('/api/records',args)
  if operation=='record_execution':return self.api.call('/api/records',{'kind':'execution','data':args.get('data')})
  if operation=='submit_computation':return self.api.call('/api/jobs',args)
  if operation=='read_job':return self.api.call('/api/jobs/'+quote(args.get('job_id',''),safe=''))
  if operation=='export_material_package':return self.api.call('/api/operations/export_material_package',args)
  if operation=='compile_workflow':return self.api.call('/api/workflows/compile',args)
  if operation=='run_workflow':return self.api.call('/api/workflows',args)
  if operation=='read_workflow':return self.api.call('/api/workflows/'+quote(args.get('run_id',''),safe=''))
  if operation=='checkpoint_workflow':
   if set(args)!={'run_id'}:raise ValueError('Checkpoint requires only run_id')
   return self.api.call('/api/workflows/'+quote(args['run_id'],safe='')+'/checkpoint',{})
  if operation=='resume_workflow':
   if set(args)-{'checkpoint_id','request_key'} or not args.get('checkpoint_id'):raise ValueError('Resume requires checkpoint_id and optional request_key')
   return self.api.call('/api/workflows/'+quote(args['checkpoint_id'],safe='')+'/resume',{'request_key':args.get('request_key')})
  operation=ALIASES.get(operation,operation)
  if operation not in self.operations:raise ValueError('Tool is not registered')
  return self.api.call('/api/operations/'+quote(operation,safe=''),args)
 def dispatch(self,request):
  if not isinstance(request,dict) or request.get('jsonrpc')!='2.0':return {'jsonrpc':'2.0','id':None,'error':{'code':-32600,'message':'Invalid JSON-RPC request'}}
  key=request.get('id');method=request.get('method');params=request.get('params',{})
  if 'id' not in request:return None
  try:
   if not isinstance(params,dict):raise ValueError('Object params required')
   if method=='initialize':
    requested=params.get('protocolVersion','2024-11-05')
    protocol=requested if requested in ('2024-11-05','2025-03-26','2025-06-18') else '2024-11-05'
    result={'protocolVersion':protocol,'capabilities':{'tools':{'listChanged':False}},'serverInfo':{'name':'POLYFORGE','version':__version__}}
   elif method=='ping':result={}
   elif method=='tools/list':result={'tools':self.tools()}
   elif method=='tools/call':
    try:
     value=self.invoke(params.get('name'),params.get('arguments',{}))
     result={'content':[{'type':'text','text':json.dumps(value,allow_nan=False)}],'structuredContent':value,'isError':False}
    except (ValueError,KeyError,TypeError) as exc:result={'content':[{'type':'text','text':str(exc)}],'isError':True}
   else:return {'jsonrpc':'2.0','id':key,'error':{'code':-32601,'message':'Method not found'}}
   return {'jsonrpc':'2.0','id':key,'result':result}
  except (ValueError,KeyError,TypeError) as exc:return {'jsonrpc':'2.0','id':key,'error':{'code':-32602,'message':str(exc)}}


def serve_stdio(endpoint='http://127.0.0.1:8080',input_stream=None,output_stream=None):
 bridge=Bridge(endpoint);input_stream=input_stream or sys.stdin;output_stream=output_stream or sys.stdout
 while True:
  line=input_stream.readline(MAX_MESSAGE+1)
  if not line:break
  if len(line)>MAX_MESSAGE:
   while line and not line.endswith('\n'):line=input_stream.readline(MAX_MESSAGE+1)
   response={'jsonrpc':'2.0','id':None,'error':{'code':-32600,'message':'MCP request exceeds 4 MiB'}}
  else:
   try:response=bridge.dispatch(loads_finite_json(line))
   except ValueError:response={'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Parse error'}}
  if response is not None:output_stream.write(json.dumps(response,allow_nan=False)+'\n');output_stream.flush()
