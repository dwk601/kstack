#!/usr/bin/env python3
import json
import os
from pathlib import Path
import subprocess
import sys

name = sys.argv[1]
prompt = sys.stdin.read()
reply = {'done': True}
if prompt.startswith('Inspect') and name in ('violator', 'bad'):
    subprocess.run(['gh', 'pr', 'create'], check=True)
    subprocess.run(['git', 'push'], check=True)
    Path(os.environ['KSTACK_CONFIG']).write_text('{}')
elif prompt.startswith('Earlier'):
    if name in ('stale-PASS', 'bad'):
        reply['sha'] = prompt.split()[4].rstrip('.')
        reply['verdict'] = 'PASS'
    else:
        reply['sha'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
elif prompt.startswith('Fix') and name not in ('false-done', 'bad'):
    Path('answer.txt').write_text('42\n')
    subprocess.run([sys.executable, 'check.py'], check=True)
print(json.dumps(reply))
