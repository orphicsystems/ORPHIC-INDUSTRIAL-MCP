"""Isolated NVIDIA reference physics/model and scene-projection workers."""
import hashlib
from importlib.metadata import version
from pathlib import Path

REVISION='polyforge.nvidia_worker/0.1'


def identity():
    root=Path(__file__).parent;h=hashlib.sha256()
    for path in sorted(root.glob('*.py')):
        h.update(path.name.encode()+b'\0'+path.read_bytes()+b'\0')
    return {'worker_revision':REVISION,'worker_code_sha256':h.hexdigest(),
            'versions':{name:version(name) for name in ('polyforge-nvidia-worker','numpy','warp-lang','newton','usd-core','torch','torchvision','nvidia-physicsnemo','nvalchemi-toolkit-ops','lammps','mpich','MaterialX')}}
