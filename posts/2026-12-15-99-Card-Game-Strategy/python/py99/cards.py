"""Cards and the deck.

A Card only knows its rank and suit. What a card *does* to the running total
lives in `rules.Rules`, so house rules are a setting rather than a code change.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
SUITS = ("C", "D", "H", "S")  # clubs, diamonds, hearts, spades


@dataclass(frozen=True)
class Card:
    rank: str
    suit: str

    def __str__(self) -> str:  # e.g. "10H", "KS"
        return f"{self.rank}{self.suit}"


def full_deck() -> list[Card]:
    """A standard 52-card deck in a fixed (unshuffled) order."""
    return [Card(rank, suit) for suit in SUITS for rank in RANKS]


class Deck:
    """The draw pile.

    When the draw pile runs out, the game hands back the discard pile and we
    reshuffle it with `refill()`. (Assumption, see the post's rules section.)
    """

    def __init__(self, rng: random.Random, cards: list[Card] | None = None):
        self.rng = rng
        self.cards = list(cards) if cards is not None else full_deck()
        self.rng.shuffle(self.cards)

    def __len__(self) -> int:
        return len(self.cards)

    def draw(self) -> Card | None:
        """Take the top card, or None if the pile is empty."""
        return self.cards.pop() if self.cards else None

    def refill(self, discards: list[Card]) -> None:
        """Shuffle the discard pile back in as the new draw pile."""
        self.cards.extend(discards)
        self.rng.shuffle(self.cards)
