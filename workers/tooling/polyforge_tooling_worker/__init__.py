"""Fixed, isolated CAD construction; never a caller-supplied script or CAM host."""
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path


def identity():
    root = Path(__file__).parent
    code = b''.join(p.name.encode() + b'\0' + p.read_bytes() for p in sorted(root.glob('*.py')))
    return {
        'worker_revision': 'polyforge.tooling_worker/0.1',
        'worker_code_sha256': sha256(code).hexdigest(),
        'versions': {name: version(name) for name in ['polyforge-tooling-worker', 'cadquery', 'cadquery-ocp', 'vtk', 'numpy']},
    }
