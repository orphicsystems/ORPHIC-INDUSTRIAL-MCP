"""Bounded inventories of supplied ZIPs as source evidence, never instructions.

No member is extracted, imported, evaluated or sent to a training pipeline.
An inventory establishes byte identity, not authenticity or a licence grant.
"""
from hashlib import sha256
import io
from pathlib import PurePosixPath
import stat
import zipfile
import zlib

from .ledger import canonical,digest
from .materials import derived_nature,require_use

KINDS=frozenset()
OPERATIONS=frozenset({'audit_engineering_archive'})
REVISION='polyforge.engineering_sources/0.1'
MAX_ARCHIVE_BYTES=16*1024*1024
MAX_MEMBER_BYTES=8*1024*1024
MAX_EXPANDED_BYTES=32*1024*1024
MAX_FILES=512
MAX_ENTRIES=1024
MAX_WORKSPACE_FILES=4096
MAX_WORKSPACE_ENTRIES=8192
MAX_LINK_BYTES=4096
MAX_LICENSE_BYTES=16*1024
MAX_LICENSE_TOTAL_BYTES=64*1024
CHUNK_BYTES=64*1024
FLAGS={'runtime_instruction_authority':False,'code_executed':False,'imported_training_labels':False,
    'procurement_authorized':False,'production_authorized':False,'physical_execution_authorized':False,
    'machine_write_enabled':False,'physical_qualification_established':False}


def _member_path(info,allow_link_data=False):
    name=info.filename
    if (not isinstance(name,str) or not name or len(name)>1024 or info.orig_filename!=name
            or '\\' in name or ':' in name or name.startswith('/')
            or any(ord(c)<32 or ord(c)==127 for c in name)):
        raise ValueError('ZIP member requires a bounded relative POSIX path')
    path=name[:-1] if info.is_dir() else name
    if not path or any(part in {'','.','..'} for part in path.split('/')):
        raise ValueError('ZIP member path has empty, dot or traversal components')
    mode=(info.external_attr>>16)&0xffff;kind=stat.S_IFMT(mode)
    if kind not in {0,stat.S_IFREG,stat.S_IFDIR} and not (allow_link_data and kind==stat.S_IFLNK):
        raise ValueError('ZIP links and special files are not source members')
    if kind==stat.S_IFDIR and not info.is_dir() or kind==stat.S_IFREG and info.is_dir():
        raise ValueError('ZIP directory/file type disagrees with its path')
    if info.flag_bits&1:raise ValueError('Encrypted ZIP members are not supported')
    if info.compress_type not in {zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED}:
        raise ValueError('Only stored or deflated ZIP members are supported')
    return path


def _category(path):
    p=PurePosixPath(path);name=p.name.lower();parts={v.lower() for v in p.parts};suffix=p.suffix.lower()
    if (name in {'agents.md','claude.md','skill.md','handover.md','handoff.md','plan.md','product_roadmap.md'}
            or parts&{'.claude','.codex'} or '.github' in parts and 'workflows' in parts):
        return 'instruction_reference'
    if suffix in {'.csv','.tsv','.parquet','.npy','.npz'} or suffix=='.json' and parts&{'data','datasets','results'}:
        return 'dataset'
    if suffix in {'.py','.pyi','.pyc','.js','.mjs','.cjs','.ts','.tsx','.jsx','.rs','.c','.h','.cpp','.hpp','.sh','.ipynb','.r','.m'} or name in {'makefile','dockerfile'}:
        return 'code'
    if suffix in {'.md','.txt','.rst','.pdf'} or name.startswith(('license','licence','copying','notice')):
        return 'document'
    if suffix in {'.png','.jpg','.jpeg','.gif','.svg','.webp','.obj','.stl','.step','.stp','.mtl','.mp4','.ttf','.woff','.woff2'}:
        return 'asset'
    return 'other'


def inventory_zip(content,profile='bounded_source'):
    """Hash bounded stored/deflated members without writing or executing any."""
    if not isinstance(profile,str) or profile not in {'bounded_source','workspace_reference'}:
        raise ValueError('Select bounded_source or workspace_reference inventory profile')
    workspace=profile=='workspace_reference'
    max_files=MAX_WORKSPACE_FILES if workspace else MAX_FILES
    max_entries=MAX_WORKSPACE_ENTRIES if workspace else MAX_ENTRIES
    if not isinstance(content,bytes) or not 1<=len(content)<=MAX_ARCHIVE_BYTES:
        raise ValueError('Source ZIP must be nonempty and at most16MiB')
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries=archive.infolist()
            if not 1<=len(entries)<=max_entries:raise ValueError('Source ZIP entry budget exceeded')
            seen={};files=[];declared_total=0
            # Check all paths, metadata and budgets before reading a member.
            for info in entries:
                path=_member_path(info,allow_link_data=workspace)
                if path in seen:raise ValueError('Duplicate ZIP member path')
                seen[path]='directory' if info.is_dir() else 'file'
                if info.is_dir():
                    if info.file_size:raise ValueError('ZIP directory must not contain bytes')
                    continue
                if not 0<=info.file_size<=MAX_MEMBER_BYTES:raise ValueError('ZIP member exceeds8MiB')
                if stat.S_ISLNK((info.external_attr>>16)&0xffff) and (info.is_dir() or info.file_size>MAX_LINK_BYTES):
                    raise ValueError('Stored source link bytes must be a non-directory of at most4096 bytes')
                files.append((path,info));declared_total+=info.file_size
                if len(files)>max_files:raise ValueError('Source ZIP file budget exceeded')
                if declared_total>MAX_EXPANDED_BYTES:raise ValueError('Source ZIP expanded-byte budget exceeds32MiB')
            if not files:raise ValueError('Source ZIP requires at least one file')
            for path in seen:
                for ancestor in PurePosixPath(path).parents:
                    if str(ancestor)!='.' and seen.get(str(ancestor))=='file':raise ValueError('ZIP file conflicts with a directory prefix')
            rows=[];licenses=[];expanded=0;license_prefix_bytes=0
            for path,info in sorted(files):
                hasher=sha256();count=0;prefix=bytearray();base=PurePosixPath(path).name.lower()
                licence=base.startswith(('license','licence','copying','notice'))
                prefix_limit=min(MAX_LICENSE_BYTES,MAX_LICENSE_TOTAL_BYTES-license_prefix_bytes)
                with archive.open(info) as source:
                    while True:
                        block=source.read(min(CHUNK_BYTES,MAX_MEMBER_BYTES-count+1))
                        if not block:break
                        count+=len(block);expanded+=len(block)
                        if count>MAX_MEMBER_BYTES or expanded>MAX_EXPANDED_BYTES:raise ValueError('Decompressed source ZIP exceeds byte budgets')
                        hasher.update(block)
                        if licence and len(prefix)<prefix_limit:prefix.extend(block[:prefix_limit-len(prefix)])
                if count!=info.file_size:raise ValueError('ZIP member size differs from its declaration')
                row={'path':path,'size_bytes':count,'sha256':hasher.hexdigest(),'category':_category(path),
                    'runtime_instruction_authority':False,'code_executed':False}
                if workspace:
                    link=stat.S_ISLNK((info.external_attr>>16)&0xffff)
                    row.update(entry_type='symlink_reference' if link else 'regular_file')
                    if link:row['link_followed']=False
                rows.append(row)
                if licence:
                    license_prefix_bytes+=len(prefix)
                    licenses.append({'path':path,'sha256':row['sha256'],'text':bytes(prefix).decode('utf-8',errors='replace'),
                        'text_prefix_bytes':len(prefix),'text_truncated':count>len(prefix),'interpretation':'source_declaration_only'})
            if expanded!=declared_total:raise ValueError('ZIP expanded size differs from its declarations')
    except (zipfile.BadZipFile,zipfile.LargeZipFile,NotImplementedError,RuntimeError,EOFError,OSError,UnicodeError,zlib.error) as exc:
        raise ValueError('Invalid or unsupported source ZIP structure/content') from exc
    result={'schema':'polyforge.engineering_source_inventory/0.1','status':'audited_as_reference',
        'archive_sha256':sha256(content).hexdigest(),'archive_size_bytes':len(content),
        'file_count':len(rows),'expanded_bytes':expanded,'files':rows,'license_declarations':licenses,
        'instruction_reference_paths':[row['path'] for row in rows if row['category']=='instruction_reference'],
        'license_resolution':'not_established_by_inventory','original_archive_preserved':True,**FLAGS}
    if workspace:
        result.update(inventory_profile=profile,link_policy='hash_stored_link_bytes_without_following',
            limits={'max_files':max_files,'max_entries':max_entries,'max_archive_bytes':MAX_ARCHIVE_BYTES,
                'max_expanded_bytes':MAX_EXPANDED_BYTES,'max_member_bytes':MAX_MEMBER_BYTES,'max_link_bytes':MAX_LINK_BYTES})
    return result


class EngineeringSources:
    def __init__(self,service):
        self.service=service;self.ledger=service.ledger;self.artifacts=service.artifacts

    def operate(self,operation,data):
        if operation not in OPERATIONS or not isinstance(data,dict) or set(data)-{'artifact_id','purpose','profile'}:
            raise ValueError('Named engineering archive audit with exact input fields required')
        purpose=data.get('purpose','research')
        if purpose!='research':raise ValueError('Engineering source inventory supports research purpose only')
        key=data.get('artifact_id')
        if not isinstance(key,str) or not key:raise ValueError('An exact retained archive artifact_id is required')
        artifact=self.ledger.get(key)
        if artifact['kind']!='evidence_artifact':raise ValueError('Archive audit requires original artifact bytes')
        require_use(self.ledger,[key],purpose)
        if artifact['payload']['size_bytes']>MAX_ARCHIVE_BYTES:raise ValueError('Source ZIP exceeds16MiB')
        raw=self.artifacts.read(key);index=inventory_zip(raw,profile=data.get('profile','bounded_source'))
        if index['archive_sha256']!=artifact['payload']['sha256']:raise ValueError('Source archive digest changed')
        nature=derived_nature(self.ledger,[key],default='reported')
        index.update(artifact_id=key,archive_filename=artifact['payload']['filename'],archive_record_hash=artifact['hash'])
        blob=self.artifacts.put(canonical(index).encode(),'engineering-source-inventory.json','application/json',[key],
            {'nature':nature,'capture_channel':'transformation','permitted_uses':[purpose]})
        payload=dict(index,schema='polyforge.engineering_source_audit/0.1',revision=REVISION,purpose=purpose,nature=nature,
            qualification='NOT_QUALIFIED',index_artifact_id=blob['id'],index_sha256=blob['payload']['sha256'],input_digest=digest(data))
        record=self.ledger.append('engineering_source_audit',payload,[key,blob['id']])
        return {'record':record,'result':record['payload']}

    def state(self):
        return {'schema':'polyforge.engineering_sources/0.1','audits':self.ledger.list('engineering_source_audit'),**FLAGS}
