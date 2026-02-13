import sys
from pathlib import Path
from pprint import pprint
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
