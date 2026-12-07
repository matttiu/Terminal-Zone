"""Terminal Zone engine.

The engine knows *how* the Zone works. It never knows *what* is in it.
Every name, number, faction, item and map lives in a content pack under
``content/``; this package only implements mechanisms that read them.
"""

__version__ = "2.2.0"
ENGINE_API = 1
