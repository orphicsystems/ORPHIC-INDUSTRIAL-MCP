"""Real MaterialX appearance inspection and retained evidence boundaries."""
from contextlib import nullcontext
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.material_assets import MaterialAssets
from polyforge.nvidia_worker import NvidiaWorker
from polyforge.service import Service

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / '.workers/nvidia/bin/python'
XML = '''<?xml version="1.0" encoding="UTF-8"?>
<materialx version="1.39">
  <standard_surface name="Paint" type="surfaceshader">
    <input name="base_color" type="color3" value="0.2, 0.4, 0.8" colorspace="lin_rec709"/>
    <input name="specular_roughness" type="float" value="0.35"/>
  </standard_surface>
  <surfacematerial name="Coating" type="material">
    <input name="surfaceshader" type="surfaceshader" nodename="Paint"/>
  </surfacematerial>
</materialx>'''


@unittest.skipUnless(WORKER.is_file(), 'Optional MaterialX worker requires scripts/setup-nvidia.sh')
class MaterialAssetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.temp.name) / 'appearance.sqlite3')
        self.assets = MaterialAssets(self.service, NvidiaWorker(WORKER))
        self.source = self.service.record('source', {'title': 'Synthetic appearance fixture',
            'content': 'Rendering colours and roughness; no engineering measurements.', 'origin': 'local',
            'nature': 'synthetic', 'permitted_uses': ['research', 'display']})
        self.material = self.service.record('material', {'name': 'Declared ASA identity', 'family': 'ASA'})
        self.original = self.blob(XML)

    def tearDown(self):
        self.temp.cleanup()

    def blob(self, xml, uses=None, parents=None, nature='synthetic'):
        return self.service.artifacts.put(xml.encode('utf-8') if isinstance(xml, str) else xml,
            'appearance.mtlx', 'application/xml', [self.source['id']] if parents is None else parents,
            {'nature': nature, 'permitted_uses': uses or ['research', 'display']})

    def request(self, **updates):
        request = {'artifact_id': self.original['id'], 'source_ids': [self.source['id']],
                   'material_id': self.material['id']}
        request.update(updates)
        return self.assets.operate('inspect_materialx_asset', request)

    def test_actual_materialx_validation_bindings_and_exact_retained_bytes(self):
        result = self.request()['result']
        self.assertEqual(result['status'], 'appearance_document_valid')
        self.assertEqual(result['materialx_version'], '1.39.5')
        self.assertEqual(result['artifact_sha256'], hashlib.sha256(XML.encode()).hexdigest())
        self.assertEqual(self.service.artifacts.read(result['artifact_id']), XML.encode())
        inspection = json.loads(self.service.artifacts.read(result['inspection_artifact_id']))
        self.assertEqual(inspection['xml_sha256'], result['artifact_sha256'])
        self.assertTrue(inspection['document_validation']['valid'])
        self.assertFalse(inspection['resource_resolution_performed'])
        self.assertFalse(inspection['shader_execution_performed'])
        self.assertFalse(inspection['document_upgrade_performed'])
        colour = result['nodes'][0]['inputs'][0]
        self.assertEqual(colour['type'], 'color3')
        self.assertEqual(colour['value'], [.2, .4, .8])
        self.assertEqual(colour['color_space'], 'lin_rec709')
        self.assertIsNone(colour['unit'])
        self.assertEqual(result['material_bindings'][0]['shader_bindings'][0]['resolved_node_path'], 'Paint')
        self.assertEqual(result['nodes'][0]['node_definition'], 'ND_standard_surface_surfaceshader')
        self.assertEqual(result['unknown_categories'], [])
        self.assertEqual(len(result['worker_code_sha256']), 64)
        library = result['standard_library']
        self.assertEqual(len(library['sha256']), 64)
        self.assertTrue(library['loaded_files'])
        self.assertTrue(all(entry['path'].startswith('libraries/') and len(entry['sha256']) == 64 for entry in library['files']))
        self.assertFalse(any(Path(entry['path']).is_absolute() for entry in library['files']))

    def test_appearance_identity_never_authors_physics_or_qualification(self):
        before = len(self.service.ledger.list('physics_model'))
        record = self.request()['record']
        result = record['payload']
        self.assertEqual(result['material_id'], self.material['id'])
        self.assertEqual(result['material_hash'], self.material['hash'])
        self.assertEqual(result['material_binding_status'], 'declared_identity_only')
        self.assertEqual(result['scope'], 'software_appearance_document_only')
        self.assertEqual(result['nature'], 'synthetic')
        self.assertEqual(result['qualification'], 'NOT_QUALIFIED')
        for key in ('engineering_properties_bound', 'solver_parameters_changed',
                    'physical_qualification_established', 'production_authorized', 'machine_write_enabled'):
            self.assertIs(result[key], False)
        self.assertEqual(len(self.service.ledger.list('physics_model')), before)
        ancestry = {r['id'] for r in self.service.ledger.package(record['id'])['records']}
        self.assertTrue({self.source['id'], self.original['id'], self.material['id']} <= ancestry)
        for invented in ('density', 'thermal_conductivity', 'tensile_strength', 'physics_model_id'):
            self.assertNotIn(invented, result)

    def test_native_validation_failure_and_missing_values_are_retained_without_defaults(self):
        xml = XML.replace(' value="0.35"', '')
        result = self.request(artifact_id=self.blob(xml)['id'], material_id=None)['result']
        self.assertEqual(result['status'], 'appearance_document_invalid')
        self.assertFalse(result['document_validation']['valid'])
        self.assertIn('binds no value', result['document_validation']['message'])
        value = result['nodes'][0]['inputs'][1]
        self.assertIsNone(value['value'])
        self.assertIsNone(value['value_string'])
        self.assertEqual(value['value_status'], 'unreported')
        self.assertIsNone(result['material_id'])
        self.assertEqual(result['material_binding_status'], 'unbound')

    def test_unknown_categories_and_units_remain_explicit(self):
        xml = '''<materialx version="1.39"><polyforge_unknown name="Unresolved" type="vector3">
          <input name="offset" type="vector3" value="-1, 2, 3" unit="millimeter" unittype="distance"/>
          <input name="application_tag" type="polyforge_custom_type" value="opaque_tag"/>
          </polyforge_unknown></materialx>'''
        result = self.request(artifact_id=self.blob(xml)['id'])['result']
        self.assertEqual(result['status'], 'appearance_document_unresolved')
        self.assertTrue(result['document_validation']['valid'])
        self.assertFalse(result['definition_resolution']['complete'])
        self.assertEqual(result['unknown_categories'], ['polyforge_unknown'])
        self.assertIn('polyforge_custom_type', result['unknown_types'])
        port = result['nodes'][0]['inputs'][0]
        self.assertEqual(port['value'], [-1., 2., 3.])
        self.assertEqual(port['unit'], 'millimeter')
        self.assertEqual(port['unit_type'], 'distance')
        self.assertEqual(result['nodes'][0]['inputs'][1]['value_status'], 'unparsed_type')
        self.assertIsNone(result['nodes'][0]['inputs'][1]['value'])

    def test_node_graph_matrix_tuples_and_output_connections_are_retained(self):
        xml = '''<materialx version="1.39"><nodegraph name="Matrices">
          <constant name="Transform" type="matrix44"><input name="value" type="matrix44"
           value="1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1"/></constant>
          <output name="out" type="matrix44" nodename="Transform"/>
          </nodegraph></materialx>'''
        result = self.request(artifact_id=self.blob(xml)['id'])['result']
        self.assertEqual(len(result['nodes'][0]['inputs'][0]['value']), 16)
        graph = result['node_graphs'][0]
        self.assertEqual(graph['path'], 'Matrices')
        self.assertEqual(graph['outputs'][0]['connection']['nodename'], 'Transform')

    def test_restricted_ancestry_is_checked_before_bytes_or_worker(self):
        restricted = self.service.record('source', {'title': 'Display rights only', 'content': 'Restricted appearance',
            'origin': 'local', 'permitted_uses': ['display']})
        artifact = self.blob(XML, parents=[restricted['id']], nature='reported')
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('bytes touched')), \
                patch.object(self.assets.worker, 'call', side_effect=AssertionError('worker touched')):
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.request(artifact_id=artifact['id'])
        # A permitted display transformation does not silently require research rights.
        result = self.request(artifact_id=artifact['id'], source_ids=[restricted['id']], purpose='display')['result']
        self.assertEqual(result['purpose'], 'display')
        self.assertEqual(result['nature'], 'reported')

    def test_material_reference_must_be_exact_existing_material_kind(self):
        with patch.object(self.assets.worker, 'call', side_effect=AssertionError('worker touched')):
            with self.assertRaisesRegex(ValueError, 'kind'):
                self.request(material_id=self.source['id'])
            with self.assertRaises(ValueError):
                self.request(material_id=0)
            with self.assertRaisesRegex(ValueError, 'Unsupported'):
                self.request(physics_model_id='invented')

    def test_unsafe_worker_rejections_and_worker_failures_remain_failed_evidence(self):
        unsafe = self.blob('<!DOCTYPE materialx [<!ENTITY x SYSTEM "file:///etc/passwd">]><materialx version="1.39"/>')
        for request, failure in (({'artifact_id': unsafe['id']}, None), ({}, ValueError('worker unavailable'))):
            before = len(self.service.ledger.list('material_appearance_asset'))
            manager = patch.object(self.assets.worker, 'call', side_effect=failure) if failure else nullcontext()
            with manager:
                with self.assertRaises(ValueError) as caught:
                    self.request(**request)
            record = self.service.ledger.get(caught.exception.result_record_id)
            self.assertEqual(record['kind'], 'material_appearance_failure')
            self.assertEqual(record['payload']['status'], 'failed')
            self.assertEqual(len(self.service.ledger.list('material_appearance_asset')), before)
            self.assertFalse(record['payload']['engineering_properties_bound'])

    def test_changed_worker_digest_cannot_be_retained_as_success(self):
        response = self.assets.worker.call('inspect_materialx', {'xml': XML})
        response['xml_sha256'] = '0' * 64
        with patch.object(self.assets.worker, 'call', return_value=response), self.assertRaisesRegex(ValueError, 'digest') as caught:
            self.request()
        record = self.service.ledger.get(caught.exception.result_record_id)
        self.assertEqual(record['kind'], 'material_appearance_failure')

    def test_invalid_utf8_and_oversize_sources_fail_before_worker(self):
        for content in (b'\xff\xfe invalid XML', b'x' * (1024 * 1024 + 1)):
            artifact = self.blob(content)
            with patch.object(self.assets.worker, 'call', side_effect=AssertionError('worker touched')):
                with self.assertRaises(ValueError) as caught:
                    self.request(artifact_id=artifact['id'])
            self.assertEqual(self.service.ledger.get(caught.exception.result_record_id)['kind'], 'material_appearance_failure')


class MaterialAssetPreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('materialx_preflight_contract',
            ROOT / 'workers/nvidia/polyforge_nvidia_worker/materialx_asset.py')
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def test_resources_and_executable_libraries_are_rejected_without_materialx(self):
        snippets = [
            '<!DOCTYPE materialx [<!ENTITY x "payload">]><materialx/>',
            '<?xml-stylesheet href="https://example.org/style"?><materialx/>',
            '<materialx xmlns:xi="http://www.w3.org/2001/XInclude"><xi:include href="other.mtlx"/></materialx>',
            '<materialx><include href="other.mtlx"/></materialx>',
            '<materialx fileprefix="textures"><standard_surface name="S"/></materialx>',
            '<materialx><image name="I" type="color3"><input name="file" type="filename" value="texture.png"/></image></materialx>',
            '<materialx><nodegraph name="N" sourceuri="file:///tmp/library.mtlx"/></materialx>',
            '<materialx><implementation name="I" file="shader.glsl"/></materialx>',
            '<materialx><nodedef name="ND_supplied" node="custom" type="float"/></materialx>',
            '<materialx><constant name="I" type="string"><input name="value" type="string" value="../secret"/></constant></materialx>',
            '<materialx><constant name="I" type="string"><input name="value" type="string" value="C:\\secret"/></constant></materialx>',
            '<?xml version="1.0" encoding="ISO-8859-1"?><materialx/>',
        ]
        for xml in snippets:
            with self.subTest(xml=xml), self.assertRaises(ValueError):
                self.module._preflight(xml)

    def test_nonfinite_wrong_tuple_and_unsupported_array_literals_fail(self):
        for kind, value in (('float', 'nan'), ('float', 'inf'), ('float', '1e300'),
                            ('integer', '2147483648'), ('boolean', '1'), ('color3', '1, 2'),
                            ('matrix44', '1, 2, 3'), ('floatarray', '1, 2, 3')):
            xml = '<materialx><constant name="N" type="' + kind + '"><input name="value" type="' + kind + '" value="' + value + '"/></constant></materialx>'
            with self.subTest(kind=kind, value=value), self.assertRaises(ValueError):
                self.module._preflight(xml)

    def test_document_depth_and_element_budgets_are_enforced(self):
        deep = '<materialx>' + '<nodegraph name="N">' * 64 + '</nodegraph>' * 64 + '</materialx>'
        many = '<materialx>' + '<constant name="N" type="float"/>' * 2048 + '</materialx>'
        for xml in (deep, many):
            with self.subTest(size=len(xml)), self.assertRaisesRegex(ValueError, 'bounded'):
                self.module._preflight(xml)

    def test_missing_values_remain_null_and_signed_colour_values_are_not_clamped(self):
        self.assertEqual(self.module._literal('float', None), (None, 'unreported'))
        self.assertEqual(self.module._literal('color3', '-1, 2.5, 0'), ([-1., 2.5, 0.], 'reported'))
        self.assertEqual(self.module._literal('opaque', 'unknown'), (None, 'unparsed_type'))


if __name__ == '__main__':
    unittest.main()
