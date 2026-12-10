import json
import shutil
import subprocess
from pathlib import Path
from benchmark import run

reference = None
for tool in ['rslib', 'tsdown']:
    run(tool, 'default')
    output = Path('verified-' + tool)
    shutil.copytree('out', output)
    result = subprocess.check_output([
        'node', '--no-warnings', '--experimental-vm-modules',
        'validate.mjs', str(output), tool,
    ], text=True)
    Path('artifacts-' + tool + '.json').write_text(result)
    data = json.loads(result)
    assert len(data['outputs']) == 3
    for name, bundle in data['outputs'].items():
        assert len(bundle['exports']) == 20
        if reference is None:
            reference = bundle['exports']
        assert reference == bundle['exports']
        print(tool, name, bundle['gzip'], 'gzip bytes')
    print(tool, len(data['dts']), 'declaration files')
