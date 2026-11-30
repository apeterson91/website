"""py99: a small simulator for the card game 99 (Adam's house rules).

Modules
    cards       Card, Deck
    rules       Rules config (card effects, Jack, bust handling)
    player      GameState (what a player can see), Player
    strategies  decision rules + make_strategy("threshold:80")
    game        Game: one game from deal to loser
    tournament  head_to_head, round_robin, tables, example_game,
                sample_stuck_rate (columnar output for R)

Pure standard library, so reticulate needs no extra packages.
"""

from . import cards, game, player, rules, strategies, tournament
from .cards import Card, Deck
from .game import Game
from .rules import Rules
from .strategies import make_strategy

__all__ = [
    "cards",
    "game",
    "player",
    "rules",
    "strategies",
    "tournament",
    "Card",
    "Deck",
    "Game",
    "Rules",
    "make_strategy",
]
