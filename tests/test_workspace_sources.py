"""Larger source trees and stored link bytes remain nonexecuting evidence."""
from hashlib import sha256
import io
import json
from pathlib import Path
import stat
import tempfile
import unittest
import zipfile

from polyforge.engineering_sources import inventory_zip
from polyforge.service import Service


def workspace(count=1,link=None):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for i in range(count):z.writestr(f'workspace/src/unit_{i}.rs',f'// retained source {i}\n')
        if link is not None:
            info=zipfile.ZipInfo('workspace/CLAUDE.md');info.create_system=3
            info.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(info,link)
    return out.getvalue()


class WorkspaceSourceTests(unittest.TestCase):
    def test_larger_workspace_requires_explicit_profile_and_retains_each_member(self):
        raw=workspace(2268)
        with self.assertRaisesRegex(ValueError,'budget'):inventory_zip(raw)
        result=inventory_zip(raw,profile='workspace_reference')
        self.assertEqual(result['file_count'],2268)
        self.assertEqual(result['inventory_profile'],'workspace_reference')
        self.assertEqual(result['files'][0]['entry_type'],'regular_file')
        self.assertEqual(result['archive_sha256'],sha256(raw).hexdigest())
        self.assertFalse(result['code_executed']);self.assertFalse(result['runtime_instruction_authority'])

    def test_stored_symlink_is_hashed_as_bytes_and_never_followed(self):
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'private-source';target.write_bytes(b'this must not be read as source')
            link=str(target).encode();raw=workspace(link=link)
            with self.assertRaisesRegex(ValueError,'links|special'):inventory_zip(raw)
            result=inventory_zip(raw,profile='workspace_reference')
            row=next(r for r in result['files'] if r['path'].endswith('/CLAUDE.md'))
            self.assertEqual(row['sha256'],sha256(link).hexdigest())
            self.assertEqual(row['size_bytes'],len(link));self.assertEqual(row['entry_type'],'symlink_reference')
            self.assertFalse(row['link_followed']);self.assertEqual(row['category'],'instruction_reference')
            self.assertNotEqual(row['sha256'],sha256(target.read_bytes()).hexdigest())

    def test_workspace_profile_remains_bounded_and_rejects_nonfiles(self):
        for raw in (workspace(4097),workspace(link=b'x'*4097)):
            with self.assertRaises(ValueError):inventory_zip(raw,profile='workspace_reference')
        for profile in ('unbounded','',None,True,{}):
            with self.subTest(profile=profile),self.assertRaises(ValueError):inventory_zip(workspace(),profile=profile)
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:
            info=zipfile.ZipInfo('workspace/device');info.create_system=3;info.external_attr=(stat.S_IFCHR|0o600)<<16;z.writestr(info,b'')
        with self.assertRaises(ValueError):inventory_zip(out.getvalue(),profile='workspace_reference')

    def test_ledger_and_review_replay_bind_the_selected_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            service=Service(Path(directory)/'ledger.sqlite3');raw=workspace(520,link=b'AGENTS.md')
            a=service.artifacts.put(raw,'workspace.zip','application/zip',[],{'nature':'reported','permitted_uses':['research']})
            result=service.operate('audit_engineering_archive',{'artifact_id':a['id'],'profile':'workspace_reference'})['record']
            index=json.loads(service.artifacts.read(result['payload']['index_artifact_id']))
            self.assertEqual(index['inventory_profile'],'workspace_reference')
            self.assertEqual(service.retrofit._archive_audit(result,'research')['files'],index['files'])
            altered=json.loads(json.dumps(result));altered['payload']['inventory_profile']='bounded_source'
            with self.assertRaises(ValueError):service.retrofit._archive_audit(altered,'research')
            self.assertTrue(service.ledger.verify_chain()['valid'])


if __name__=='__main__':unittest.main()
