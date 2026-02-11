import sys, traceback

try:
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
