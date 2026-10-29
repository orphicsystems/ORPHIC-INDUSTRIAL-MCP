#!/usr/bin/env bash
set -euo pipefail
POLYFORGE_SCIENCE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
POLYFORGE_SCIENCE_ENV="$POLYFORGE_SCIENCE_ROOT/.workers/scientific"
POLYFORGE_SOURCE_CACHE="${POLYFORGE_CACHE_DIR:-/workspace/.cache}/polyforge-scientific-sources/polyconstruct"
POLYFORGE_POLYCONSTRUCT_REVISION=ccaecfc21ba28e9514fb6cdd6cd14f7d5b1a8b91
cd "$POLYFORGE_SCIENCE_ROOT"
python -m venv "$POLYFORGE_SCIENCE_ENV"
"$POLYFORGE_SCIENCE_ENV/bin/python" -m pip install --disable-pip-version-check --require-hashes --no-deps -r workers/scientific/build-requirements.lock
"$POLYFORGE_SCIENCE_ENV/bin/python" -m pip install --disable-pip-version-check --require-hashes --no-deps --no-build-isolation -r workers/scientific/requirements.lock
if [[ ! -d "$POLYFORGE_SOURCE_CACHE/.git" ]]; then
    if [[ -e "$POLYFORGE_SOURCE_CACHE" ]]; then
        echo 'The scientific-source cache exists without Git metadata; preserve it and select a clean cache.' >&2
        exit 1
    fi
    mkdir -p "$(dirname -- "$POLYFORGE_SOURCE_CACHE")"
    git clone --no-checkout --filter=blob:none https://github.com/OMaraLab/polyconstruct.git "$POLYFORGE_SOURCE_CACHE"
    git -C "$POLYFORGE_SOURCE_CACHE" fetch --depth=1 origin "$POLYFORGE_POLYCONSTRUCT_REVISION"
    git -C "$POLYFORGE_SOURCE_CACHE" checkout --detach "$POLYFORGE_POLYCONSTRUCT_REVISION"
fi
if [[ "$(git -C "$POLYFORGE_SOURCE_CACHE" rev-parse HEAD)" != "$POLYFORGE_POLYCONSTRUCT_REVISION" ]]; then
    echo 'Scientific-source cache revision differs from the pinned PolyConstruct commit; refusing to reset it.' >&2
    exit 1
fi
POLYFORGE_POLYCONF_BUILD="$(mktemp -d /tmp/polyforge-polyconf.XXXXXX)"
trap 'rm -rf -- "$POLYFORGE_POLYCONF_BUILD"' EXIT
for POLYFORGE_COMPONENT in polyconf polytop; do
    mkdir -p "$POLYFORGE_POLYCONF_BUILD/$POLYFORGE_COMPONENT"
    git -C "$POLYFORGE_SOURCE_CACHE" archive "$POLYFORGE_POLYCONSTRUCT_REVISION:$POLYFORGE_COMPONENT" | tar -x -C "$POLYFORGE_POLYCONF_BUILD/$POLYFORGE_COMPONENT"
    "$POLYFORGE_SCIENCE_ENV/bin/python" -m pip install --disable-pip-version-check --no-deps --no-build-isolation "$POLYFORGE_POLYCONF_BUILD/$POLYFORGE_COMPONENT"
done
"$POLYFORGE_SCIENCE_ENV/bin/python" -m pip install --disable-pip-version-check --no-deps --no-build-isolation ./workers
(cd /tmp && "$POLYFORGE_SCIENCE_ENV/bin/python" -m pip check)
if [[ "${POLYFORGE_SKIP_GROMACS:-0}" != 1 ]]; then
    python - "$POLYFORGE_SCIENCE_ROOT/workers/scientific/gromacs-lock.json" <<'PY'
import hashlib,json,os,platform,subprocess,sys,urllib.request
from pathlib import Path
if platform.system()!='Linux' or platform.machine() not in ('x86_64','amd64'):
    raise SystemExit('Frozen GROMACS runtime targets Debian13/Linux x86_64; set POLYFORGE_SKIP_GROMACS=1 for Python tools only.')
root=Path(os.environ.get('POLYFORGE_GROMACS_ROOT','/workspace/.cache/polyforge-gromacs'))
(root/'debs').mkdir(parents=True,exist_ok=True)
for item in json.loads(Path(sys.argv[1]).read_text())['packages']:
    target=root/'debs'/item['filename']
    if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest()!=item['sha256']:
        incoming=target.with_suffix(target.suffix+'.incoming')
        try:
            with urllib.request.urlopen(item['url'],timeout=90) as response,incoming.open('wb') as output:
                while block:=response.read(1024*1024):output.write(block)
            if hashlib.sha256(incoming.read_bytes()).hexdigest()!=item['sha256']:
                raise SystemExit('Frozen signed-APT artifact checksum mismatch: '+item['package'])
            os.replace(incoming,target)
        finally:incoming.unlink(missing_ok=True)
    subprocess.run(['dpkg-deb','-x',str(target),str(root)],check=True)
print('GROMACS frozen signed-APT packages verified and extracted')
PY
fi
"$POLYFORGE_SCIENCE_ENV/bin/python" -m polyforge_scientific_worker <<'JSON'
{"operation":"probe","input":{}}
JSON
"$POLYFORGE_SCIENCE_ENV/bin/python" -m polyforge_scientific_worker <<'JSON'
{"operation":"describe_polymer","input":{"psmiles":"*CC*"}}
JSON
