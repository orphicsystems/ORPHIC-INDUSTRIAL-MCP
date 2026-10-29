"""Bounded strict-JSON worker protocol with fixed CAD and offline CAM operations."""
from contextlib import redirect_stdout
import json
import sys

from . import identity

MAX_INPUT = 64 * 1024
MAX_OUTPUT = 16 * 1024 * 1024


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON keys are not accepted')
        result[key] = value
    return result


def dispatch(operation, data):
    if operation == 'probe':
        if data:
            raise ValueError('Probe takes no input fields')
        import cadquery
        return {
            'schema': 'polyforge.tooling_runtime/0.1',
            'operations': ['probe', 'generate_insert_pair'],
            'extension_operations': ['generate_mould_assembly', 'plan_prismatic_cam'],
            'offline_cam_profiles': ['prismatic_seating_plate/0.1'],
            'backend': 'CadQuery/OpenCASCADE',
            'cadquery_imported': bool(cadquery.Workplane),
            'cam_available': False,
            'machine_write_enabled': False,
        }
    if operation == 'generate_insert_pair':
        from .cad import generate_insert_pair
        return generate_insert_pair(data)
    if operation == 'generate_mould_assembly':
        from .assembly import generate_mould_assembly
        return generate_mould_assembly(data)
    if operation == 'plan_prismatic_cam':
        from .cam import plan_prismatic_cam
        return plan_prismatic_cam(data)
    raise ValueError('Unregistered tooling worker operation')


def main():
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT + 1)
        if len(raw) > MAX_INPUT:
            raise ValueError('Tooling input exceeds 64KiB')
        request = json.loads(raw, object_pairs_hook=unique_object,
                             parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
        if not isinstance(request, dict) or set(request) != {'operation', 'input'}:
            raise ValueError('Exactly operation and input are required')
        if not isinstance(request['operation'], str) or not isinstance(request['input'], dict):
            raise ValueError('Named operation and object input required')
        with redirect_stdout(sys.stderr):
            result = dispatch(request['operation'], request['input'])
            result.update(identity())
        output = json.dumps({'ok': True, 'result': result}, allow_nan=False, separators=(',', ':')).encode()
        if len(output) > MAX_OUTPUT:
            raise ValueError('Tooling response exceeds 16MiB')
        sys.stdout.buffer.write(output)
    except Exception as exc:
        sys.stdout.write(json.dumps({'ok': False, 'error': str(exc), 'error_type': type(exc).__name__}, allow_nan=False))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
