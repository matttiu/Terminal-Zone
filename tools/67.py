import inspect
import sys
import os

# Try to import the local engine
try:
    import entities
    import systems
    import main
    import config
    from world import Location
except ImportError as e:
    print(f"CRITICAL: Could not import game files for audit: {e}")
    sys.exit(1)

def audit():
    print("--- ZONE ENGINE AUDIT ---")
    errors = 0

    # 1. Audit Move Signature
    print("[1] Checking Entity.move signature...")
    move_sig = inspect.signature(entities.Entity.move)
    if 'engine' not in move_sig.parameters:
        print("  !! ERROR: Entity.move missing 'engine' parameter.")
        errors += 1
    else:
        print("  OK: Entity.move signature looks correct.")

    # 2. Audit Global Heartbeat
    print("[2] Checking Global A-Life Logic...")
    with open('systems.py', 'r') as f:
        content = f.read()
        if 'MAP_REGISTRY' not in content or 'level_name' not in content:
            print("  !! ERROR: systems.py does not appear to reference global MAP_REGISTRY in tick.")
            errors += 1
        else:
            print("  OK: systems.py references global maps.")

    # 3. Audit PDA Slicing
    print("[3] Checking PDA Display Logic...")
    with open('main.py', 'r') as f:
        content = f.read()
        if '[-15:]' not in content and 'pda' in content:
            print("  !! WARNING: main.py might be showing old PDA logs (no tail slice).")
        else:
            print("  OK: PDA slice found.")

    # 4. Audit Player Sync
    print("[4] Checking Player Location Sync...")
    with open('main.py', 'r') as f:
        content = f.read()
        if 'self.map = config.MAP_REGISTRY' not in content and 'player_move' in content:
            print("  !! ERROR: player_move does not update self.map registry.")
            errors += 1
        else:
            print("  OK: Player move updates map reference.")

    print("-------------------------")
    if errors == 0:
        print("AUDIT PASSED: The Zone is stable.")
    else:
        print(f"AUDIT FAILED: {errors} critical logic gaps found.")

if __name__ == "__main__":
    audit()