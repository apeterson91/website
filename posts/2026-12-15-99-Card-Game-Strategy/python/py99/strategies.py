"""Decision rules: which card to play.

Every strategy implements `choose(hand, state, rng) -> index into hand`. The
game only calls it when at least one card in the hand is legal, and every
strategy here only ever returns a legal card.

Rules (see the Decision rules section of the post):

    Random       any legal card, uniformly
    Cautious     legal card that raises the total least
    Aggressive   legal card that raises the total most (a King at a low
                 total counts as a big raise)
    Hoarder      largest legal non-safe card; spend safe cards only when
                 forced, and spend the King last
    Threshold(t) Aggressive while total < t, Hoarder from t on
    KingDump     play a King as soon as you hold one, otherwise Hoarder

Build one from a short text spec with `make_strategy("threshold:80")`.
"""

from __future__ import annotations

import random

from .cards import Card
from .player import GameState


class Strategy:
    name = "base"

    def choose(self, hand: list[Card], state: GameState, rng: random.Random) -> int:
        raise NotImplementedError

    @property
    def label(self) -> str:
        """Name used in results tables, e.g. 'Threshold(80)'."""
        return self.name

    # helpers shared by the subclasses --------------------------------------
    @staticmethod
    def legal(hand: list[Card], state: GameState) -> list[int]:
        return [i for i, c in enumerate(hand) if state.rules.is_legal(c, state.total)]

    @staticmethod
    def delta(card: Card, state: GameState) -> int:
        """How much `card` changes the total right now."""
        return state.rules.apply(card, state.total) - state.total


class RandomStrategy(Strategy):
    name = "Random"

    def choose(self, hand, state, rng):
        return rng.choice(self.legal(hand, state))


class Cautious(Strategy):
    name = "Cautious"

    def choose(self, hand, state, rng):
        # Ties go to the first card in hand: deterministic given the deal.
        return min(self.legal(hand, state), key=lambda i: self.delta(hand[i], state))


class Aggressive(Strategy):
    name = "Aggressive"

    def choose(self, hand, state, rng):
        return max(self.legal(hand, state), key=lambda i: self.delta(hand[i], state))


class Hoarder(Strategy):
    name = "Hoarder"

    def choose(self, hand, state, rng):
        legal = self.legal(hand, state)
        rules = state.rules
        unsafe = [i for i in legal if not rules.is_safe(hand[i])]
        if unsafe:
            return max(unsafe, key=lambda i: self.delta(hand[i], state))
        # Forced to spend a safe card. Keep the King for last, and otherwise
        # keep the total as high as possible (9 or J, then 5, then 10).
        # TODO(Adam): is this the right order of safe cards to give up?
        return min(
            legal,
            key=lambda i: (hand[i].rank == "K", -rules.apply(hand[i], state.total)),
        )


class Threshold(Strategy):
    name = "Threshold"

    def __init__(self, tau: int = 80):
        self.tau = int(tau)
        self._low = Aggressive()
        self._high = Hoarder()

    @property
    def label(self):
        return f"Threshold({self.tau})"

    def choose(self, hand, state, rng):
        rule = self._low if state.total < self.tau else self._high
        return rule.choose(hand, state, rng)


class KingDump(Strategy):
    name = "KingDump"

    def __init__(self):
        self._fallback = Hoarder()

    def choose(self, hand, state, rng):
        for i, c in enumerate(hand):
            if c.rank == "K":  # a King is always legal
                return i
        return self._fallback.choose(hand, state, rng)


REGISTRY = {
    "random": RandomStrategy,
    "cautious": Cautious,
    "aggressive": Aggressive,
    "hoarder": Hoarder,
    "threshold": Threshold,
    "kingdump": KingDump,
}


def make_strategy(spec: str | Strategy) -> Strategy:
    """Build a strategy from a spec like 'hoarder' or 'threshold:85'.

    Specs are plain strings so they pass cleanly from R through reticulate.
    """
    if isinstance(spec, Strategy):
        return spec
    name, _, arg = str(spec).strip().lower().partition(":")
    name = name.replace("-", "").replace("_", "")
    if name not in REGISTRY:
        raise ValueError(f"Unknown strategy {spec!r}; choose from {sorted(REGISTRY)}")
    cls = REGISTRY[name]
    return cls(int(arg)) if arg else cls()
