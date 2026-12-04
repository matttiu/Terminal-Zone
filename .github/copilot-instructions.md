# Project: TERMINAL ZONE

## The vision
A hardcore, system-driven text survival game. The world must feel alive through
A-Life simulation — and it must be a **modular engine**, so anyone can drop in
their own JSON content pack and play a different Zone without writing Python.

## The rule that outranks the others
**No hardcoding.** Nothing under `engine/` may name a faction, location, item,
NPC or balance number belonging to the game world. Those live in `content/`.

If you are about to write `if faction == "Bandit"`, `"Rookie Village"`, or a
bare threshold like `health < 30`, stop. The right move is:
- a new field on a content schema (`engine/model/*.py`), and
- a mechanism in the engine that reads it.

The test: could someone ship a completely different setting — different
factions, maps, items, dialogue — by editing only JSON? If not, the change is
in the wrong layer.

## Where things go
- `engine/content/` — loading, validating and merging content packs
- `engine/model/` — content parsed into typed objects (items, factions, roles,
  maps, dialogue, balance)
- `engine/sim/` — actors, AI, combat, environment, population, the tick
- `engine/ui/` — rendering, the map, front ends, conversations, commands.
  The game never prints: commands call `game.say()` and `game.show()`.
- `content/<pack>/` — the actual game world

## Working rules
1. **Systemic over scripted.** Build the rule, not the encounter. AI behaviour
   is a `Role` in `entities.json`; it has no thresholds of its own in Python.
2. **Targeting is by tag, never by name.** A role seeks nodes tagged `hotspot`;
   the map decides which those are.
3. **Fail loudly.** Content errors raise `ContentError` naming the file and
   field. Never `except: pass` — a swallowed exception is a bug you will pay for
   later at ten times the price.
4. **The turn contract.** A tick is atomic: environment, decisions, engagement,
   combat, upkeep. The UI reads world state only after a tick completes.
5. **Seeded randomness.** Draw from `engine.rng.Rng`, never the global `random`,
   so `--seed` reproduces a run exactly.

## Verifying a change
```
python -m pytest                           the suite, including the crash bot
python main.py --validate                  content still resolves
python main.py --simulate 500 --seed 1     A-Life is stable over time
python main.py --content content/dark_valley --validate   layering still works
python -m tools.survivor --games 20        balance: a careful bot should mostly live
```

The default world is `content/hollow`; `content/core` is the small classic
prototype. New systems must default to off so older packs play unchanged.
Player, modding and engine docs live in `docs/`; update them with the change.
