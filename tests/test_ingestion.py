"""Signal transformations exercise numerical meaning and retained original data."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from polyforge.artifacts import ArtifactStore
from polyforge.ingestion import Ingestion
from polyforge.ledger import Ledger
from polyforge.manufacturing_demo import seed_manufacturing
from polyforge.service import Service


class SignalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.temp.name)/'ledger.sqlite3')
        self.store = ArtifactStore(self.ledger)
        self.ingestion = Ingestion(self.ledger,self.store)

    def tearDown(self):
        self.temp.cleanup()

    def csv(self,content,nature='synthetic',uses=None):
        channel={'synthetic':'synthetic_generator','physical':'instrument','reported':'document'}[nature]
        return self.store.put(content.encode(),'original.csv','text/csv',metadata={
            'permitted_uses':uses if uses is not None else ['research'],'nature':nature,'capture_channel':channel})

    def curve(self,artifact,**extra):
        return self.ingestion.operate('derive_curve_features',dict(
            artifact_id=artifact['id'],time_column='time',value_column='signal',
            time_unit='s',value_unit='g',**extra))

    def test_analytic_triangle_area_and_raw_output_provenance(self):
        source = 'time,signal\n0,0\n1,2\n2,0\n'
        artifact = self.csv(source)
        response = self.curve(artifact)
        result=response['result']
        self.assertEqual(result['features']['trapezoidal_area'],2)
        self.assertEqual(result['features']['time_weighted_mean'],1)
        self.assertEqual(result['features']['maximum'],2)
        self.assertEqual(result['features']['area_unit'],'g*s')
        self.assertEqual(self.store.read(artifact['id']),source.encode())
        output=self.store.read(result['output_artifact_id'])
        self.assertEqual(hashlib.sha256(output).hexdigest(),result['output_sha256'])
        self.assertIn(b'baseline_corrected_value',output)
        keys={r['id'] for r in self.ledger.package(response['record']['id'])['records']}
        self.assertTrue({artifact['id'],result['output_artifact_id']}.issubset(keys))

    def test_irregular_time_coordinates_are_integrated_as_recorded(self):
        result=self.curve(self.csv('time,signal\n0,0\n1,2\n3,2\n'))['result']
        self.assertEqual(result['features']['trapezoidal_area'],5)
        self.assertFalse(result['sampling']['uniform'])
        self.assertEqual(result['sampling']['max_step_s'],2)

    def test_baseline_subtraction_is_explicit_and_raw_features_remain(self):
        result=self.curve(self.csv('time,signal\n0,4\n1,6\n2,8\n'),baseline={'mode':'constant','value':2,'unit':'g'})['result']
        self.assertEqual(result['features']['trapezoidal_area'],8)
        self.assertEqual(result['features']['raw_trapezoidal_area'],12)
        self.assertEqual(result['features']['minimum'],2)
        self.assertEqual(result['features']['raw_minimum'],4)

    def test_filtering_does_not_turn_smoothed_peak_into_raw_peak(self):
        result=self.curve(self.csv('time,signal\n0,0\n1,2\n2,0\n3,0\n4,0\n'),filter={'method':'moving_average','window':3})['result']
        self.assertEqual(result['features']['raw_maximum'],2)
        self.assertEqual(result['features']['maximum'],1)
        self.assertEqual(result['filter']['window_basis'],'samples')
        self.assertEqual(result['filter']['edge_policy'],'truncate_window')

    def test_absolute_temperature_and_interval_conversion_remain_distinct(self):
        artifact=self.csv('time,signal\n0,25\n1,26\n')
        request={'artifact_id':artifact['id'],'time_column':'time','value_column':'signal',
                 'time_unit':'min','value_unit':'C','output_value_unit':'K',
                 'quantity_kind':'absolute_temperature','baseline':{'mode':'constant','value':25,'unit':'C'}}
        result=self.ingestion.operate('derive_curve_features',request)['result']
        self.assertAlmostEqual(result['features']['raw_minimum'],298.15)
        self.assertAlmostEqual(result['features']['trapezoidal_area'],30)
        self.assertEqual(result['features']['derived_quantity_kind'],'temperature_interval')
        request.update(quantity_kind='temperature_interval',baseline={'mode':'none'},time_unit='s')
        interval=self.ingestion.operate('derive_curve_features',request)['result']
        self.assertEqual(interval['features']['raw_minimum'],25)
        self.assertEqual(interval['features']['trapezoidal_area'],25.5)

    def test_invalid_coordinates_and_overflow_do_not_create_derived_artifacts(self):
        for content,extra in [
            ('time,signal\n0,1\n0,2\n',{}),
            ('time,signal\n1,1\n0,2\n',{}),
            ('time,signal\n0,NaN\n1,2\n',{}),
            ('time,signal\n0,1e308\n1e308,1e308\n',{}),
        ]:
            artifact=self.csv(content)
            before=len(self.ledger.list())
            with self.subTest(content=content),self.assertRaises(ValueError):
                self.curve(artifact,**extra)
            self.assertEqual(len(self.ledger.list()),before)

    def test_source_permissions_restrict_transformation_use(self):
        artifact=self.csv('time,signal\n0,1\n1,2\n',uses=['internal'])
        with self.assertRaisesRegex(ValueError,'does not permit'):
            self.curve(artifact)
        result=self.curve(artifact,permitted_use='internal')['result']
        output=self.ledger.get(result['output_artifact_id'])
        self.assertEqual(output['payload']['permitted_uses'],['internal'])

    def test_censored_measurement_retains_bound_and_raw_cells(self):
        artifact=self.csv('value,qualifier,uncertainty\n<0.1,,0.01\n2,=,0.2\n')
        response=self.ingestion.operate('ingest_measurement_csv',{
            'artifact_id':artifact['id'],'columns':{'value':'value','qualifier':'qualifier','uncertainty':'uncertainty'},
            'property':'mass','unit':'g','method_revision':'balance/1'})
        data=response['result']
        self.assertEqual(data['normalized_count'],2)
        first=self.ledger.get(data['observation_ids'][0])
        self.assertEqual(first['payload']['value'],0.1)
        self.assertEqual(first['payload']['qualifier'],'<')
        self.assertEqual(data['rows'][0]['raw_cells']['value'],'<0.1')
        self.assertEqual(first['payload']['nature'],'synthetic')

    def test_physical_rows_without_specimens_remain_awaiting_lineage(self):
        artifact=self.csv('value\n5.5\n',nature='physical')
        result=self.ingestion.operate('ingest_measurement_csv',{
            'artifact_id':artifact['id'],'columns':{'value':'value'},'property':'mass','unit':'g','method_revision':'balance/1'})['result']
        self.assertEqual(result['normalized_count'],0)
        self.assertEqual(result['awaiting_lineage_count'],1)
        self.assertEqual(result['rows'][0]['normalized']['nature'],'physical')
        self.assertEqual(self.ledger.list('observation'),[])

    def test_reported_rows_without_sources_do_not_become_observations(self):
        artifact=self.csv('value\n5.5\n',nature='reported')
        result=self.ingestion.operate('ingest_measurement_csv',{
            'artifact_id':artifact['id'],'columns':{'value':'value'},'property':'mass','unit':'g','method_revision':'report/1'})['result']
        self.assertEqual(result['awaiting_lineage_count'],1)
        self.assertEqual(self.ledger.list('observation'),[])

    def test_import_cannot_upgrade_source_origin_or_fabricate_channel(self):
        artifact=self.csv('value\n5.5\n')
        base={'artifact_id':artifact['id'],'columns':{'value':'value'},'property':'mass','unit':'g','method_revision':'balance/1'}
        with self.assertRaises(ValueError):
            self.ingestion.operate('ingest_measurement_csv',dict(base,nature='physical'))
        physical=self.csv('value\n5.5\n',nature='physical')
        with self.assertRaises(ValueError):
            self.ingestion.operate('ingest_measurement_csv',dict(base,artifact_id=physical['id'],channel='model'))

    def test_malformed_headers_reporting_limits_and_rows_are_rejected(self):
        for content in ('value,value\n1,2\n','value\n1,2\n','value\nND\n','value\nNaN\n','value\n'):
            artifact=self.csv(content)
            before=len(self.ledger.list())
            with self.subTest(content=content),self.assertRaises(ValueError):
                self.ingestion.operate('ingest_measurement_csv',{
                    'artifact_id':artifact['id'],'columns':{'value':'value'},'property':'mass','unit':'g','method_revision':'balance/1'})
            self.assertEqual(len(self.ledger.list()),before)


class ProcessImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.service=Service(Path(self.temp.name)/'ledger.sqlite3')
        self.ledger=self.service.ledger
        self.ids=seed_manufacturing(self.service)
        self.store=ArtifactStore(self.ledger)
        self.ingestion=Ingestion(self.ledger,self.store)

    def tearDown(self):
        self.temp.cleanup()

    def request(self,csv_text):
        artifact=self.store.put(csv_text.encode(),'cycles.csv','text/csv',metadata={
            'permitted_uses':['research'],'nature':'synthetic','capture_channel':'synthetic_generator'})
        return {'artifact_id':artifact['id'],'work_order_id':self.ids['work_order_ids'][0],
                'columns':{'cycle_number':'cycle','started_at':'time','status':'status',
                           'actuals':{'pack_pressure':{'column':'pressure','unit':'bar'},
                                      'melt_temperature':{'column':'temperature','unit':'C'}}}}

    def test_process_import_retains_outcomes_missing_signals_and_source_ancestry(self):
        data=self.request('cycle,time,status,pressure,temperature\n9,2026-10-28T00:00:00Z,completed,450,230\n10,2026-10-28T00:00:30Z,rejected,440,\n11,2026-10-28T00:01:00Z,interrupted,,229\n')
        response=self.ingestion.operate('normalize_process_csv',data)
        result=response['result']
        self.assertEqual(result['row_count'],3)
        self.assertEqual(result['missing_signal_count'],2)
        cycles=[self.ledger.get(key) for key in result['cycle_ids']]
        self.assertEqual([r['payload']['status'] for r in cycles],['completed','rejected','interrupted'])
        self.assertEqual(cycles[0]['payload']['actuals']['pack_pressure']['value'],450)
        analysis=self.service.operate('analyze_cycles',{'work_order_id':data['work_order_id']})['result']
        ninth=next(row for row in analysis['cycles'] if row['cycle_number']==9)
        pressure=next(d for d in ninth['deviations'] if d['parameter']=='pack_pressure')
        self.assertEqual(pressure['delta'],0)
        ids={r['id'] for r in self.ledger.package(response['record']['id'])['records']}
        self.assertIn(data['artifact_id'],ids)
        self.assertIn(self.ids['recipe_id'],ids)
        self.assertTrue(self.ledger.verify_chain()['valid'])

    def test_late_bad_timestamp_rolls_back_every_cycle_in_batch(self):
        data=self.request('cycle,time,status,pressure,temperature\n9,2026-10-28T00:00:00Z,completed,450,230\n10,2026-10-28T00:00:30,completed,440,230\n')
        before=len(self.ledger.list())
        with self.assertRaisesRegex(ValueError,'timestamp'):
            self.ingestion.operate('normalize_process_csv',data)
        self.assertEqual(len(self.ledger.list()),before)
        self.assertEqual(len(self.ledger.list('cycle')),24)
        self.assertEqual(self.ledger.list('process_import'),[])

    def test_late_duplicate_existing_cycle_rolls_back_prior_new_row(self):
        data=self.request('cycle,time,status,pressure,temperature\n9,2026-10-28T00:00:00Z,completed,450,230\n1,2026-10-28T00:00:30Z,completed,440,230\n')
        before=len(self.ledger.list())
        with self.assertRaisesRegex(ValueError,'already exists'):
            self.ingestion.operate('normalize_process_csv',data)
        self.assertEqual(len(self.ledger.list()),before)
        self.assertEqual(len(self.ledger.list('cycle')),24)

    def test_duplicate_rows_in_one_import_are_not_silently_dropped(self):
        data=self.request('cycle,time,status,pressure,temperature\n9,2026-10-28T00:00:00Z,completed,450,230\n9,2026-10-28T00:00:30Z,completed,440,230\n')
        with self.assertRaisesRegex(ValueError,'duplicate'):
            self.ingestion.operate('normalize_process_csv',data)
        self.assertEqual(len(self.ledger.list('cycle')),24)

    def test_unbounded_cycle_identifiers_are_rejected_before_integer_conversion(self):
        data=self.request('cycle,time,status,pressure,temperature\n1e99,2026-10-28T00:00:00Z,completed,450,230\n')
        with self.assertRaisesRegex(ValueError,'64-bit'):
            self.ingestion.operate('normalize_process_csv',data)

    def test_import_cannot_relabel_synthetic_process_as_physical(self):
        data=self.request('cycle,time,status,pressure,temperature\n9,2026-10-28T00:00:00Z,completed,450,230\n')
        with self.assertRaisesRegex(ValueError,'nature'):
            self.ingestion.operate('normalize_process_csv',dict(data,nature='physical'))

    def test_physical_observation_import_reuses_existing_specimen_lineage(self):
        material=self.service.record('material',{'name':'Declared physical material','family':'thermoplastic'})
        grade=self.service.record('grade',{'name':'Declared physical grade','material_id':material['id'],'supplier':'Example','specification_revision':'1'})
        lot=self.service.record('lot',{'name':'Declared physical lot','grade_id':grade['id']})
        campaign=self.service.record('campaign',{'name':'Declared physical mass study','family':'thermoplastic','adapter':'manual_protocol',
            'formulation':{'basis':'mass_as_supplied','ingredients':[{'id':grade['id'],'amount':100}]},
            'requirements':[{'property':'mass','min':5,'unit':'g','method_revision':'weigh/1'}]})
        plan=self.service.operate('compile_campaign',{'campaign_id':campaign['id']})['record']
        execution=self.service.record('execution',{'plan_id':plan['id'],'status':'completed','nature':'physical'})
        specimen=self.service.record('specimen',{'name':'Declared measured specimen','execution_id':execution['id'],'lot_id':lot['id'],'method_revision':'weigh/1','conditions':{'temperature_c':23}})
        artifact=self.store.put(b'mass,uncertainty\n5500,100\n','balance.csv','text/csv',metadata={
            'permitted_uses':['research'],'nature':'physical','capture_channel':'instrument'})
        result=self.ingestion.operate('ingest_measurement_csv',{'artifact_id':artifact['id'],
            'columns':{'value':'mass','uncertainty':'uncertainty'},'property':'mass','unit':'mg','method_revision':'weigh/1',
            'context':{'specimen_id':specimen['id'],'conditions':{'temperature_c':23},'scope':{'lot_id':lot['id']}}})['result']
        observation=self.ledger.get(result['observation_ids'][0])
        self.assertEqual(observation['payload']['value'],5.5)
        self.assertEqual(observation['payload']['uncertainty'],.1)
        self.assertEqual(observation['payload']['nature'],'physical')
        self.assertIn(specimen['id'],observation['parents'])
        self.assertIn(artifact['id'],observation['parents'])
