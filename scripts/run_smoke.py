"""Quick smoke runner for the game — safe to run from anywhere.
This script ensures the project root is on sys.path and does a few
read-only calls to exercise the UI and a single tick of the engine.
"""
import sys
from pathlib import Path

def ensure_project_root_on_path():
    try:
        root = Path(__file__).resolve().parents[1]
    except Exception:
        root = Path.cwd()
    root_str = str(root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)

ensure_project_root_on_path()

try:
    from main import Game
except Exception as e:
    print('Failed to import Game from main:', e)
    raise

if __name__ == '__main__':
    g = Game()
    print('HUD:')
    g.display_hud()
    print('\nLOOK:')
    g.look()
    print('\nSCAVENGE:')
    try:
        g.scavenge()
    except Exception as e:
        print('Scavenge failed:', e)
    print('\nMOVE to Mill:')
    try:
        res = g.move('Mill')
        print('Move result:', res)
    except Exception as e:
        print('Move failed:', e)
    print('\nTICK:')
    try:
        g.tick()
        print('Ticked. Turn:', g.engine.turn)
    except Exception as e:
        print('Tick failed:', e)
