import sys, traceback
import os

try:
    # ensure project root on sys.path so top-level imports work when running tools/*
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
    import main
    g = main.Game()
    print('\n--- Starting 20-tick simulation ---')
    for i in range(20):
        print(f'== TICK {i+1} ==')
        g.tick()
    print('--- Simulation complete ---\n')
    # show last 80 PDA feed lines to console (no file I/O)
    feed = getattr(g.engine.pda, 'feed', []) or []
    if feed:
        tail = feed[-80:]
        print('--- PDA feed tail ---')
        for ln in tail:
            sys.stdout.write(ln + '\n')
    else:
        print('PDA feed empty')
except Exception:
    traceback.print_exc()
    sys.exit(1)
