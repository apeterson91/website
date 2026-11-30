"""Players and the view of the game a player is allowed to see.

A Player holds a hand and a pluggable Strategy (see strategies.py). The
strategy only ever sees a `GameState`, never the other players' hands or the
order of the draw pile.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .cards import Card
from .rules import Rules

if TYPE_CHECKING:  # avoid a circular import at runtime
    from .strategies import Strategy


@dataclass(frozen=True)
class GameState:
    """Public information at the moment a player must choose a card."""

    total: int
    direction: int  # +1 or -1
    n_players: int  # players still in the game
    seen: tuple[Card, ...]  # cards played since the last reshuffle
    rules: Rules
    turn: int


@dataclass
class Player:
    seat: int
    strategy: "Strategy"
    rng: random.Random  # for strategies that randomize
    hand: list[Card] = field(default_factory=list)

    def legal_indices(self, state: GameState) -> list[int]:
        return [i for i, c in enumerate(self.hand) if state.rules.is_legal(c, state.total)]

    def choose_card(self, state: GameState) -> int:
        """Index into `self.hand` of the card to play.

        Only called when at least one card is legal; the game handles the
        forced bust when none is.
        """
        return self.strategy.choose(self.hand, state, self.rng)
