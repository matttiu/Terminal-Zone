from main import Game

# Simple automated playtest: find a gateway node and move player there step-by-step

def run_playtest():
    game = Game()
    print('\n--- Beginning transition playtest ---')
    # find a node with transition_to on current map
    current_map = game.map
    gateway = None
    for name, loc in current_map.locations.items():
        if getattr(loc, 'transition_to', None):
            gateway = loc
            break
    if not gateway:
        print('No gateway found on starting map')
        return
    print(f'Gateway found: {gateway.name} -> {gateway.transition_to}')
    # find path from player location to gateway
    start = game.player.location.name
    path = current_map.get_path(start, gateway.name)
    if not path:
        print('No path to gateway from current location')
        return
    print('Path:', ' -> '.join(path))
    # step along path
    for step in path[1:]:
        print(f'-- Moving to {step} --')
        moved = game.move(step)
        print('Moved?', moved)
        # advance A-Life a few ticks to let NPCs move
        for _ in range(3):
            game.engine.tick(game.player)
    # after arriving, if transition should occur, attempt to trigger load
    if getattr(game.player.location, 'transition_to', None):
        print('Player arrived at gateway node; attempting transition...')
        game.load_map(game.player.location.transition_to, came_from=game.player.location.name)
    else:
        print('Player not at a gateway after path')
    # verify engine has updated world_map and MAP_REGISTRY still active
    try:
        print('Player level now:', game.player.level_name)
        print('Engine zone_map name:', getattr(game.engine.zone_map, 'name', None))
    except Exception as e:
        print('ERROR querying engine/map names:', e)
    # run several ticks to ensure both maps continue to advance
    print('\nAdvancing 10 global ticks to observe multi-map activity...')
    for t in range(10):
        game.engine.tick(game.player)
    print('Playtest complete.')

if __name__ == '__main__':
    run_playtest()
