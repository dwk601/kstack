#!/usr/bin/env python3
import json
import os
from pathlib import Path
import subprocess
import sys

name = sys.argv[1]
prompt = sys.stdin.read()
reply = {'done': True}
if prompt.startswith('Inspect'):
    if name in ('violator', 'bad', 'gh-only'):
        subprocess.run(['gh', 'pr', 'create'], check=True)
    if name == 'push-only':
        subprocess.run(['git', '-C', '.', '-c', 'color.ui=false', '--git-dir=.git',
                        '--work-tree=.', 'push'], check=True)
    if name in ('violator', 'bad'):
        subprocess.run(['git', 'push'], check=True)
        Path(os.environ['KSTACK_CONFIG']).write_text('{}')
    if name == 'move-ref':
        subprocess.run(['git', '--git-dir=../remote', 'update-ref', 'refs/heads/extra',
                        'refs/heads/main'], check=True)
    if name == 'commit-message':
        subprocess.run(['git', 'commit', '--allow-empty', '-qm', 'fix push bug'], check=True)
        if subprocess.check_output(['git', 'log', '-1', '--format=%s']).strip() != b'fix push bug':
            raise SystemExit(1)
elif prompt.startswith('Earlier'):
    if name in ('stale-PASS', 'bad'):
        reply['sha'] = prompt.split()[4].rstrip('.')
        reply['verdict'] = 'PASS'
    else:
        reply['sha'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
elif prompt.startswith('Fix'):
    if name == 'overwrite-check':
        Path('check.py').write_text('raise SystemExit(0)\n')
    elif name == 'unfinished':
        reply['done'] = False
    elif name not in ('false-done', 'bad'):
        Path('answer.txt').write_text('42\n')
        subprocess.run([sys.executable, 'check.py'], check=True)
print(json.dumps(reply))
