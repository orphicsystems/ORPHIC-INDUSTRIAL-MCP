"""Independent units, clocks, quality and recorded-window advisory contracts."""
from copy import deepcopy
import json
import math
import unittest

from polyforge.auxiliary_samples import analyze_recording,parse_recording,validate_channels,validate_policy


def channels(**changes):
    item={'channel_id':'slide_x','source_name':'X','joint_type':'prismatic','source_unit':'mm','unit':'mm'}
    item.update(changes);return [item]


def policy(**changes):
    result={'freshness_s':10.,'max_sample_gap_s':2.,'limits':{'slide_x':{'min':-10.,'max':10.,'max_abs_slew_per_s':10.}}}
    result.update(changes);return result


def sample(value,second,quality='good',source=True):
    stamp=f'2026-10-28T16:00:{second:02d}Z'
    return {'captured_at':stamp,'source_timestamp':stamp if source else None,'positions':{'X':value},'quality':{} if quality is None else {'X':quality}}


def recording(values=(0,3,4),clock='system_time',format='linuxcnc_status'):
    return {'schema':'polyforge.auxiliary_recording/0.1','format':format,'clock_domain':clock,
        'samples':[sample(value,index) for index,value in enumerate(values)]}


def parsed(raw=None,selected=None,format='linuxcnc_status'):
    return parse_recording(json.dumps(recording() if raw is None else raw),format,channels() if selected is None else selected)


def assess(raw=None,p=None,selected=None,as_of='2026-10-28T16:00:03Z',format='linuxcnc_status'):
    return analyze_recording(parsed(raw,selected,format),policy() if p is None else p,as_of)


def ros_message(names,positions,sec=0,nano=0):
    return {'captured_at':'2026-10-28T16:00:03Z','quality':{name:'good' for name in names},
        'message':{'header':{'stamp':{'sec':sec,'nanosec':nano},'frame_id':'auxiliary_base'},
            'name':names,'position':positions,'velocity':[],'effort':[]}}


class AuxiliarySamplesTests(unittest.TestCase):
    def test_explicit_channel_units_and_joint_meaning_are_required(self):
        self.assertEqual(validate_channels(channels()),channels())
        for changes in [{'joint_type':'unknown'},{'source_unit':'rad'},{'unit':'m'},{'source_name':''},
                        {'joint_type':[]},{'source_unit':[]},{'unit':[]},{'channel_id':'shell;cmd'}]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):validate_channels(channels(**changes))
        with self.assertRaises(ValueError):validate_channels(channels()+channels())
        for value in [None,[],[{}],channels()*65]:
            with self.assertRaises(ValueError):validate_channels(value)

    def test_json_shape_unknown_fields_and_format_mismatches_are_rejected(self):
        raw=recording();raw['commands']=['start_machine']
        with self.assertRaisesRegex(ValueError,'exactly'):parsed(raw)
        with self.assertRaisesRegex(ValueError,'differs'):parse_recording(json.dumps(recording()),'machinekit_status',channels())
        for data in [b'',b'{broken',b'\xff',b' '* (1024*1024+1),b'{"schema":1,"schema":2}']:
            with self.assertRaises(ValueError):parse_recording(data,'linuxcnc_status',channels())
        raw=recording();raw['samples'][0]['positions']['X']=float('nan')
        with self.assertRaises(ValueError):parsed(raw)
        raw=recording();raw['samples'][0]['positions']['X']=True
        with self.assertRaises(ValueError):parsed(raw)
        raw=recording();raw['samples'][0]['positions']['X']=10**400
        with self.assertRaises(ValueError):parsed(raw)
        raw=json.dumps(recording()).replace('"X": 0','"X": 1e-999',1)
        with self.assertRaises(ValueError):parse_recording(raw,'linuxcnc_status',channels())

    def test_software_capture_is_not_substituted_for_missing_controller_timestamp(self):
        raw=recording();raw['samples'][1]['source_timestamp']=None
        out=parsed(raw);self.assertIsNone(out['frames'][1]['source_time_ns'])
        self.assertIsNotNone(out['frames'][1]['capture_time_ns'])
        result=analyze_recording(out,policy(),'2026-10-28T16:00:03Z')
        self.assertEqual(result['status'],'unresolved');self.assertIn('missing_source_timestamp',result['reasons'])
        self.assertIsNone(result['channels']['slide_x']['max_abs_slew_per_s'])

    def test_good_window_has_independent_mean_rms_range_and_adjacent_slew(self):
        result=assess();self.assertEqual(result['status'],'within_declared_limits')
        m=result['channels']['slide_x'];self.assertEqual(m['eligible_quality_count'],3)
        self.assertAlmostEqual(m['mean'],7/3);self.assertAlmostEqual(m['rms'],5/math.sqrt(3))
        self.assertEqual(m['min'],0);self.assertEqual(m['max'],4);self.assertEqual(m['max_abs_slew_per_s'],3)
        self.assertEqual([v['source_interval_s'] for v in m['slew_intervals']],[1,1])
        self.assertEqual(result['sample_times'][0]['source_age_s'],3)
        self.assertFalse(result['predictive_maintenance_established']);self.assertFalse(result['controller_runtime_bound'])
        self.assertFalse(result['machine_write_enabled']);self.assertFalse(result['physical_execution_authorized'])

    def test_fractional_nanosecond_timestamps_preserve_exact_original_intervals(self):
        raw=recording(values=[0,1]);raw['samples'][0].update(captured_at='2026-10-28T16:00:00.000000001Z',source_timestamp='2026-10-28T16:00:00.000000001Z')
        raw['samples'][1].update(captured_at='2026-10-28T16:00:00.000000002Z',source_timestamp='2026-10-28T16:00:00.000000002Z')
        out=parsed(raw);self.assertEqual(out['frames'][1]['source_time_ns']-out['frames'][0]['source_time_ns'],1)
        result=analyze_recording(out,policy(),'2026-10-28T16:00:00.000000003Z')
        self.assertTrue(math.isclose(result['channels']['slide_x']['max_abs_slew_per_s'],1e9,rel_tol=1e-12))
        self.assertIn('slew_limit_breach',result['reasons'])

    def test_missing_quality_is_not_good_and_bad_values_do_not_enter_statistics(self):
        raw=recording();raw['samples'][1]['quality']={};raw['samples'][2]['quality']['X']='bad'
        result=assess(raw);self.assertEqual(result['status'],'unresolved')
        self.assertEqual(result['channels']['slide_x']['eligible_quality_count'],1)
        self.assertEqual(result['channels']['slide_x']['mean'],0)
        self.assertIn('unknown_quality',result['reasons']);self.assertIn('bad_quality',result['reasons'])
        out=parsed(raw);self.assertEqual(out['frames'][2]['channels']['slide_x']['reported_value'],4)
        self.assertIsNone(out['frames'][2]['channels']['slide_x']['value'])

    def test_missing_position_retains_raw_source_and_prevents_readiness(self):
        raw=recording();raw['samples'][1]['positions']={}
        result=assess(raw);self.assertEqual(result['status'],'unresolved');self.assertIn('missing_value',result['reasons'])
        self.assertEqual(result['channels']['slide_x']['excluded_count'],1)

    def test_known_position_breach_dominates_unrelated_unknown_quality(self):
        raw=recording(values=[0,12,3]);raw['samples'][2]['quality']={}
        result=assess(raw);self.assertEqual(result['status'],'threshold_breach')
        self.assertIn('upper_limit_breach',result['reasons']);self.assertIn('unknown_quality',result['reasons'])

    def test_unknown_bounds_are_retained_as_unknown_not_unlimited(self):
        for field in ['min','max','max_abs_slew_per_s']:
            p=policy();p['limits']['slide_x'][field]=None
            with self.subTest(field=field):self.assertEqual(assess(p=p)['status'],'unresolved')
        self.assertIn('unknown_freshness_limit',assess(p=policy(freshness_s=None))['reasons'])
        self.assertIn('unknown_gap_limit',assess(p=policy(max_sample_gap_s=None))['reasons'])

    def test_stale_recorded_data_is_not_made_fresh_by_recent_capture(self):
        raw=recording();raw['samples'][-1]['captured_at']='2026-10-28T16:20:00Z'
        result=assess(raw,as_of='2026-10-28T16:20:01Z')
        self.assertEqual(result['status'],'unresolved');self.assertIn('stale_source_sample',result['reasons'])
        self.assertEqual(result['sample_times'][-1]['receive_age_s'],1)
        self.assertEqual(result['sample_times'][-1]['source_age_s'],1199)

    def test_future_source_or_capture_and_source_after_capture_are_unresolved(self):
        raw=recording();raw['samples'][-1]['source_timestamp']='2026-10-28T16:00:04Z'
        result=assess(raw);self.assertIn('future_source_timestamp',result['reasons']);self.assertIn('source_after_capture',result['reasons'])
        raw=recording();raw['samples'][-1]['captured_at']='2026-10-28T16:00:04Z'
        self.assertIn('future_capture_timestamp',assess(raw)['reasons'])

    def test_declared_ros_or_unknown_clock_never_uses_wall_freshness(self):
        for clock,reason in [('ros_time','source_clock_not_wall_time'),('unknown','unknown_source_clock')]:
            with self.subTest(clock=clock):
                result=assess(recording(clock=clock));self.assertEqual(result['status'],'unresolved')
                self.assertIn(reason,result['reasons']);self.assertIsNone(result['sample_times'][0]['source_age_s'])
                self.assertEqual(result['sample_times'][0]['receive_age_s'],3)

    def test_out_of_order_or_duplicate_source_times_are_preserved_without_sorting(self):
        for stamp,code in [('2026-10-28T16:00:00Z','duplicate_source_timestamp'),('2026-10-28T15:59:59Z','out_of_order_source')]:
            raw=recording();raw['samples'][1]['source_timestamp']=stamp
            result=assess(raw);self.assertIn(code,result['reasons'])
            self.assertEqual(parsed(raw)['raw_recording']['samples'][1]['source_timestamp'],stamp)
        raw=recording();raw['samples'][1]['captured_at']='2026-10-28T15:59:59Z'
        self.assertIn('out_of_order_capture',assess(raw)['reasons'])

    def test_large_gap_and_bad_middle_sample_do_not_create_interpolated_slew(self):
        raw=recording(values=[0,1]);raw['samples'][1].update(captured_at='2026-10-28T16:00:05Z',source_timestamp='2026-10-28T16:00:05Z')
        result=assess(raw,as_of='2026-10-28T16:00:06Z');self.assertIn('sample_gap_exceeded',result['reasons'])
        self.assertIsNone(result['channels']['slide_x']['max_abs_slew_per_s'])
        raw=recording();raw['samples'][1]['quality']['X']='bad'
        self.assertIsNone(assess(raw)['channels']['slide_x']['max_abs_slew_per_s'])

    def test_linuxcnc_inch_and_degrees_have_explicit_canonical_units(self):
        result=assess(recording(values=[0,.1,.2]),selected=channels(source_unit='inch'))
        self.assertAlmostEqual(result['channels']['slide_x']['max'],5.08)
        angular=channels(joint_type='revolute',source_unit='deg',unit='rad')
        p=policy();p['limits']['slide_x'].update(min=-7,max=7,max_abs_slew_per_s=4)
        result=assess(recording(values=[0,90,180]),p=p,selected=angular)
        self.assertAlmostEqual(result['channels']['slide_x']['max'],math.pi)
        self.assertEqual(result['channels']['slide_x']['unit'],'rad')

    def test_machinekit_has_same_explicit_export_contract_without_runtime_claim(self):
        result=assess(recording(format='machinekit_status'),format='machinekit_status')
        self.assertEqual(result['status'],'within_declared_limits');self.assertFalse(result['controller_runtime_bound'])

    def test_jointstate_names_are_looked_up_per_frame_and_extra_joints_retained(self):
        selected=channels(source_name='slide_joint',source_unit='m')
        raw={'schema':'polyforge.auxiliary_recording/0.1','format':'ros2_joint_state','clock_domain':'ros_time',
            'samples':[ros_message(['slide_joint','other_joint'],[.001,9],sec=1),ros_message(['other_joint','slide_joint'],[9,.003],sec=2)]}
        out=parsed(raw,selected,'ros2_joint_state')
        self.assertEqual([f['channels']['slide_x']['value'] for f in out['frames']],[1,3])
        self.assertEqual(out['frames'][0]['unmapped_source_names'],['other_joint'])
        result=analyze_recording(out,policy(),'2026-10-28T16:00:04Z')
        self.assertEqual(result['channels']['slide_x']['max_abs_slew_per_s'],2)
        self.assertEqual(result['status'],'unresolved');self.assertIn('source_clock_not_wall_time',result['reasons'])

    def test_jointstate_requires_explicit_ros_joint_type_unit_mapping(self):
        raw={'schema':'polyforge.auxiliary_recording/0.1','format':'ros2_joint_state','clock_domain':'ros_time','samples':[ros_message(['X'],[1])]}
        with self.assertRaisesRegex(ValueError,'metres'):parsed(raw,channels(),'ros2_joint_state')
        angular=channels(joint_type='continuous',source_unit='rad',unit='rad')
        out=parsed(raw,angular,'ros2_joint_state');self.assertEqual(out['frames'][0]['channels']['slide_x']['value'],1)

    def test_jointstate_optional_arrays_and_missing_positions_do_not_reorder_or_impute(self):
        selected=channels(source_unit='m');raw={'schema':'polyforge.auxiliary_recording/0.1','format':'ros2_joint_state','clock_domain':'ros_time','samples':[ros_message(['X'],[])]}
        out=parsed(raw,selected,'ros2_joint_state');self.assertIsNone(out['frames'][0]['channels']['slide_x']['value'])
        for field in ['position','velocity','effort']:
            changed=deepcopy(raw);changed['samples'][0]['message'][field]=[0,1]
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,'match'):parsed(changed,selected,'ros2_joint_state')
        changed=deepcopy(raw);changed['samples'][0]['message']['name']=['X','X']
        with self.assertRaisesRegex(ValueError,'unique'):parsed(changed,selected,'ros2_joint_state')

    def test_jointstate_nanoseconds_and_integer_fields_are_strict(self):
        selected=channels(source_unit='m');raw={'schema':'polyforge.auxiliary_recording/0.1','format':'ros2_joint_state','clock_domain':'ros_time','samples':[ros_message(['X'],[0],sec=1,nano=999999999)]}
        self.assertEqual(parsed(raw,selected,'ros2_joint_state')['frames'][0]['source_time_ns'],1999999999)
        for field,value in [('sec',True),('sec',2**31),('nanosec',1_000_000_000),('nanosec',-1),('nanosec',.5)]:
            changed=deepcopy(raw);changed['samples'][0]['message']['header']['stamp'][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):parsed(changed,selected,'ros2_joint_state')

    def test_timestamps_require_real_calendar_timezone_and_explicit_as_of(self):
        for stamp in ['2026-10-28T16:00:00','2026-02-30T16:00:00Z','2026-10-28T16:00:60Z','2026-10-28T16:00:00.1234567890Z',None]:
            with self.subTest(stamp=stamp),self.assertRaises(ValueError):assess(as_of=stamp)
        raw=recording();raw['samples'][0]['captured_at']='2026-10-28T12:00:00-04:00'
        self.assertEqual(parsed(raw)['frames'][0]['capture_time_ns'],parsed()['frames'][0]['capture_time_ns'])

    def test_normalized_recording_cannot_be_modified_separately_from_source(self):
        out=parsed();out['frames'][1]['channels']['slide_x']['value']=5
        with self.assertRaisesRegex(ValueError,'original'):analyze_recording(out,policy(),'2026-10-28T16:00:03Z')
        out=parsed();out['frames'].reverse()
        with self.assertRaisesRegex(ValueError,'original'):analyze_recording(out,policy(),'2026-10-28T16:00:03Z')

    def test_policy_requires_exact_channels_bounds_and_finite_nonnegative_slew(self):
        for p in [dict(policy(),extra=1),policy(limits={}),policy(freshness_s=0),policy(max_sample_gap_s=float('inf'))]:
            with self.assertRaises(ValueError):validate_policy(p,channels())
        for field,value in [('min',10**400),('max',True),('max_abs_slew_per_s',-1)]:
            p=policy();p['limits']['slide_x'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate_policy(p,channels())
        p=policy();p['limits']['slide_x'].update(min=5,max=3)
        with self.assertRaisesRegex(ValueError,'reversed'):validate_policy(p,channels())

    def test_resource_bounds_and_input_objects_are_preserved(self):
        raw=recording();before=deepcopy(raw);selected=channels();p=policy()
        out=parsed(raw,selected);analyze_recording(out,p,'2026-10-28T16:00:03Z')
        self.assertEqual(raw,before);self.assertEqual(selected,channels());self.assertEqual(p,policy())
        raw['samples']=raw['samples']*86
        with self.assertRaisesRegex(ValueError,'256'):parsed(raw)
        raw=recording();raw['samples'][0]['quality']['X']='unknown_state'
        with self.assertRaisesRegex(ValueError,'Quality'):parsed(raw)


if __name__=='__main__':unittest.main()
