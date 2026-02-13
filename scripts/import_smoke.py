"""Lightweight import/smoke check for the Terminal Zone project.

Run this from any location; the script will add the repository root to
`sys.path` based on this file's location so `config` can be imported.
This reports registries and a few basic values without raising on
missing optional modules.
"""
import sys
from pathlib import Path
from pprint import pprint


def ensure_project_root_on_path():
    try:
        root = Path(__file__).resolve().parents[1]
    except Exception:
        root = Path.cwd()
    root_str = str(root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)


def main():
    ensure_project_root_on_path()
    print("Importing config...")
    try:
        import config
    except Exception as e:
        print(f"Failed to import config: {e}")
        return

    print("MAP_MODULES:")
    try:
        pprint(config.MAP_MODULES)
    except Exception:
        print("  <unavailable>")

    print("MAP_REGISTRY keys:")
    try:
        pprint(list(getattr(config, 'MAP_REGISTRY', {}).keys()))
    except Exception:
        print("  <unavailable>")

    print("TRADER_REGISTRY keys:")
    try:
        pprint(list(getattr(config, 'TRADER_REGISTRY', {}).keys()))
    except Exception:
        print("  <unavailable>")

    print("PDA_MAX_HISTORY:")
    try:
        print(config.PDA_MAX_HISTORY)
    except Exception:
        print("  <unavailable>")

    # Check that main imports without crashing
    try:
        import main
        print('Imported main module successfully.')
    except Exception as e:
        print('Failed to import main module:', e)


if __name__ == '__main__':
    main()
