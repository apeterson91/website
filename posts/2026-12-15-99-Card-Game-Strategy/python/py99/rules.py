"""Game rules as a config object.

Defaults are Adam's house rules:

    Ace        +1
    2,3,4,6,7,8 + face value          (assumed)
    5          -5
    9           0
    10        -10
    Jack        0, reverses direction; with two players the same player
                draws and plays again
    Queen     +10
    King       sets the total to exactly 99

Anyone who pushes the total over 99 is out. The remaining players keep
going until only one is left, and that player wins (elimination). Once two
players remain the game is heads-up, and a Jack means "play again".

Everything below marked ASSUMPTION is a guess to confirm against how the game
is actually played at the table.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .cards import RANKS, Card

# rank -> (kind, value). kind "add" adds value to the total, "set" sets it.
ADAM_EFFECTS: dict[str, tuple[str, int]] = {
    "A": ("add", 1),
    "2": ("add", 2),
    "3": ("add", 3),
    "4": ("add", 4),
    "5": ("add", -5),
    "6": ("add", 6),
    "7": ("add", 7),
    "8": ("add", 8),
    "9": ("add", 0),
    "10": ("add", -10),
    "J": ("add", 0),
    "Q": ("add", 10),
    "K": ("set", 99),
}


@dataclass
class Rules:
    max_total: int = 99
    start_total: int = 0  # ASSUMPTION
    hand_size: int = 3  # ASSUMPTION
    effects: dict[str, tuple[str, int]] = field(default_factory=lambda: dict(ADAM_EFFECTS))
    jack_reverses: bool = True
    # With exactly two players left, a Jack means "draw and play again".
    two_player_jack_extra_turn: bool = True
    # ASSUMPTION: the total may go below zero (e.g. a 10 played at 4 gives -6).
    # Set True to clamp at zero instead.
    floor_at_zero: bool = False
    # "elimination" (Adam's rule): the buster is out and play continues until
    #                one player is left, who wins.
    # "single_loser": the game ends at the first bust (kept for comparison).
    # With two players the two modes are the same game.
    bust_mode: str = "elimination"
    # Adam's rule: after an elimination play carries on from the total before
    # the bust card (the bust card doesn't count). Set True to start over at
    # start_total instead.
    reset_total_on_elimination: bool = False
    # Safety valve so a pathological strategy can't loop forever.
    max_turns: int = 5000

    def __post_init__(self) -> None:
        missing = set(RANKS) - set(self.effects)
        if missing:
            raise ValueError(f"No effect given for ranks: {sorted(missing)}")
        if self.bust_mode not in ("single_loser", "elimination"):
            raise ValueError(f"Unknown bust_mode {self.bust_mode!r}")
        # Precompute which ranks can never bust you, at any legal total.
        self._safe_ranks = frozenset(
            rank
            for rank in RANKS
            if all(self._apply_rank(rank, t) <= self.max_total for t in range(self.max_total + 1))
        )

    # -- card effects -------------------------------------------------------
    def _apply_rank(self, rank: str, total: int) -> int:
        kind, value = self.effects[rank]
        new_total = value if kind == "set" else total + value
        if self.floor_at_zero:
            new_total = max(new_total, 0)
        return new_total

    def apply(self, card: Card, total: int) -> int:
        """The running total after `card` is played on `total`."""
        return self._apply_rank(card.rank, total)

    def is_legal(self, card: Card, total: int) -> bool:
        """True if playing `card` does not push the total over the max."""
        return self.apply(card, total) <= self.max_total

    def is_safe(self, card: Card) -> bool:
        """True if `card` can never bust you (5, 9, 10, J, K under Adam's rules)."""
        return card.rank in self._safe_ranks

    @property
    def safe_ranks(self) -> frozenset[str]:
        return self._safe_ranks

    def reverses(self, card: Card) -> bool:
        return self.jack_reverses and card.rank == "J"
