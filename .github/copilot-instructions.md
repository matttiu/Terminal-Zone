# Project: TERMINAL ZONE (STALKER Sim)

## The Vision
A hardcore, system-driven text survival game. The world must feel "alive" through A-Life simulation. 

## Core Rules for the AI Agent:
1. **Systemic over Scripted:** Never hardcode encounters. Instead, build systems (e.g., "If NPC and Player are in the same node, trigger combat logic").
2. **Grit & Misery:** Survival mechanics must be punishing. Weight matters, radiation kills slowly, and anomalies are lethal.
3. **A-Life Simulation:** Every turn/tick, all entities in the world must update their state and location, not just the player.
4. **Technical Style:** Python 3.x, Object-Oriented, Modular (separate logic into files). Use `colorama` for terminal vibes.

## Project Structure:
- `main.py`: The central game loop.
- `world.py`: Map nodes and environment logic (Anomalies, Radiation).
- `entities.py`: Classes for Player, NPCs, and Mutants.
- `systems.py`: Combat, Inventory, and Survival math.