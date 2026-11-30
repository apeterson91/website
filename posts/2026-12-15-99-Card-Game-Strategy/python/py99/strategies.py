"""Decision rules: which card to play.

Every strategy implements `choose(hand, state, rng) -> index into hand`. The
game only calls it when at least one card in the hand is legal, and every
strategy here only ever returns a legal card.

Rules (see section 2b of the post):

    Random       any legal card, uniformly
    Cautious     legal card that raises the total least
    Aggressive   legal card that raises the total most (a King at a low
                 total counts as a big raise)
    Hoarder      largest legal non-safe card; spend safe cards only when
                 forced, and spend the King last
    Threshold(t) Aggressive while total < t, Hoarder from t on
    KingDump     play a King as soon as you hold one, otherwise Hoarder
    Lookahead    card that maximizes the chance the next player is stuck,
                 given the cards seen since the last reshuffle

Build one from a short text spec with `make_strategy("threshold:80")`.
"""

from __future__ import annotations

import random
from collections import Counter
from math import comb

from .cards import Card, full_deck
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


class Lookahead(Strategy):
    """Card counting, one move deep.

    For each legal card, compute the new total t' and the probability that a
    random hand of `hand_size` cards from the *unseen* cards has nothing legal
    at t'. Unseen = full deck minus my hand minus cards played since the last
    reshuffle. That probability is hypergeometric:

        P(stuck at t') = C(n_bad, k) / C(n_unseen, k)

    where n_bad is the number of unseen cards that would bust at t'.

    Approximations (worth a sentence in the post):
      * the next player's hand is treated as a fresh draw from unseen cards,
        even though it was dealt earlier;
      * in heads-up play a Jack gives *me* another turn, but we still score it
        as if the opponent moves next.
    Ties are broken with the Hoarder ordering.
    """

    name = "Lookahead"

    def __init__(self):
        self._tiebreak = Hoarder()

    def choose(self, hand, state, rng):
        rules = state.rules
        unseen = Counter(c.rank for c in full_deck())
        unseen.subtract(c.rank for c in hand)
        unseen.subtract(c.rank for c in state.seen)
        n_unseen = sum(max(v, 0) for v in unseen.values())
        k = rules.hand_size

        def p_stuck(card: Card) -> float:
            t_new = rules.apply(card, state.total)
            n_bad = sum(
                max(n, 0)
                for rank, n in unseen.items()
                if rules._apply_rank(rank, t_new) > rules.max_total
            )
            if n_unseen < k:
                return 0.0
            return comb(n_bad, k) / comb(n_unseen, k)

        legal = self.legal(hand, state)
        scores = {i: p_stuck(hand[i]) for i in legal}
        best = max(scores.values())
        tied = [i for i in legal if abs(scores[i] - best) < 1e-12]
        if len(tied) == 1:
            return tied[0]
        # Let Hoarder pick among the tied cards only.
        sub_hand = [hand[i] for i in tied]
        return tied[self._tiebreak.choose(sub_hand, state, rng)]


REGISTRY = {
    "random": RandomStrategy,
    "cautious": Cautious,
    "aggressive": Aggressive,
    "hoarder": Hoarder,
    "threshold": Threshold,
    "kingdump": KingDump,
    "lookahead": Lookahead,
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
