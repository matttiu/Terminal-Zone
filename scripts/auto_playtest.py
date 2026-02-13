"""Auto playtest runner for the Terminal Zone repo.

Usage:
  python scripts/auto_playtest.py --once     # run one playtest and exit
  python scripts/auto_playtest.py           # watch for changes and run on save

This is a lightweight watcher (polling-based) to avoid external deps.
"""
import sys
import time
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable or 'python'


def run_playtest():
    cmd = [PY, str(ROOT / 'scripts' / 'run_smoke.py')]
    print('\n--- Running playtest:', ' '.join(cmd))
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(p.stdout)
    return p.returncode


def scan_py_files():
    return {p: p.stat().st_mtime for p in ROOT.rglob('*.py')}


if __name__ == '__main__':
    once = '--once' in sys.argv
    if once:
        rc = run_playtest()
        sys.exit(rc)

    print('Starting watcher. Press Ctrl-C to stop.')
    last = scan_py_files()
    try:
        while True:
            time.sleep(1.0)
            cur = scan_py_files()
            if cur != last:
                print('Change detected; running playtest...')
                run_playtest()
                last = cur
    except KeyboardInterrupt:
        print('\nStopped by user')
