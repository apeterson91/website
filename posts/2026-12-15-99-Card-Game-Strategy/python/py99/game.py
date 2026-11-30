"""One game of 99, from the deal to a loser.

    game = Game(["hoarder", "random"], seed=1)
    result = game.play()      # dict of summary fields
    game.log                  # list of per-turn dicts

The deck order depends only on `seed`, so two games with the same seed and
different strategies start from the same shuffled deck (common random numbers).
"""

from __future__ import annotations

import random
from typing import Sequence

from .cards import Card, Deck
from .player import GameState, Player
from .rules import Rules
from .strategies import Strategy, make_strategy


class Game:
    def __init__(
        self,
        strategies: Sequence[str | Strategy],
        rules: Rules | None = None,
        seed: int = 0,
        first_seat: int = 0,
        deck_cards: list[Card] | None = None,  # tests can pass a stacked deck
    ):
        if len(strategies) < 2:
            raise ValueError("99 needs at least two players")
        self.rules = rules or Rules()
        self.seed = int(seed)
        self.first_seat = int(first_seat)
        self.strategies = [make_strategy(s) for s in strategies]
        # Separate random streams for the deck and for each player's choices,
        # so a randomizing strategy never changes the deck order.
        self._deck_rng = random.Random(f"deck-{self.seed}")
        self.players = [
            Player(seat=i, strategy=s, rng=random.Random(f"player-{self.seed}-{i}"))
            for i, s in enumerate(self.strategies)
        ]
        if deck_cards is not None:
            # Stacked deck: draw from the end, so reverse to keep the order given.
            self.deck = Deck(self._deck_rng, cards=[])
            self.deck.cards = list(reversed(deck_cards))
        else:
            self.deck = Deck(self._deck_rng)
        self.log: list[dict] = []

    # ------------------------------------------------------------------
    def _draw_into(self, player: Player, discards: list[Card], seen: list[Card]) -> int:
        """Draw one card for `player`; reshuffle the discards if needed.

        Returns 1 if a reshuffle happened, else 0.
        """
        reshuffled = 0
        if len(self.deck) == 0 and discards:
            self.deck.refill(discards)
            discards.clear()
            seen.clear()  # those cards are back in the unknown pool
            reshuffled = 1
        card = self.deck.draw()
        if card is not None:
            player.hand.append(card)
        return reshuffled

    def play(self) -> dict:
        rules = self.rules
        n = len(self.players)

        # Deal hand_size cards to each player, one at a time around the table.
        for _ in range(rules.hand_size):
            for p in self.players:
                card = self.deck.draw()
                if card is None:
                    raise ValueError("Not enough cards to deal")
                p.hand.append(card)

        active = list(range(n))  # seats still in the game, in table order
        pos = active.index(self.first_seat)
        direction = 1
        total = rules.start_total
        discards: list[Card] = []
        seen: list[Card] = []
        reshuffles = 0
        eliminated: list[int] = []  # seats, in the order they busted
        bust_info: dict = {}

        for turn in range(rules.max_turns):
            seat = active[pos]
            player = self.players[seat]
            state = GameState(
                total=total,
                direction=direction,
                n_players=len(active),
                seen=tuple(seen),
                rules=rules,
                turn=turn,
            )
            legal = player.legal_indices(state)
            if legal:
                idx = player.choose_card(state)
                forced = False
            else:
                idx = 0  # every card busts; which one doesn't matter
                forced = True

            card = player.hand.pop(idx)
            new_total = rules.apply(card, total)
            busted = new_total > rules.max_total
            self.log.append(
                {
                    "turn": turn,
                    "seat": seat,
                    "strategy": player.strategy.label,
                    "card": str(card),
                    "rank": card.rank,
                    "total_before": total,
                    "total_after": new_total,
                    "n_legal": len(legal),
                    "busted": busted,
                    "forced": forced,
                }
            )
            discards.append(card)
            seen.append(card)

            if busted:
                if not bust_info:  # record the first bust
                    bust_info = {
                        "bust_total": total,
                        "bust_card": card.rank,
                        "forced": forced,
                    }
                eliminated.append(seat)
                if rules.bust_mode == "single_loser" or len(active) == 2:
                    if rules.bust_mode == "elimination":
                        active.remove(seat)
                    return self._result(turn + 1, seat, active, eliminated, reshuffles, bust_info)
                # Elimination: the busted player is out and their hand goes to
                # the discards. The bust card doesn't count toward the total.
                discards.extend(player.hand)
                player.hand.clear()
                active.pop(pos)
                if rules.reset_total_on_elimination:
                    total = rules.start_total
                # Play passes to the next player in the current direction.
                # With two players left, a Jack now means "play again".
                if direction == 1:
                    pos = pos % len(active)
                else:
                    pos = (pos - 1) % len(active)
                continue

            total = new_total
            reshuffles += self._draw_into(player, discards, seen)

            if rules.reverses(card):
                if len(active) == 2 and rules.two_player_jack_extra_turn:
                    continue  # same player goes again
                direction = -direction
            pos = (pos + direction) % len(active)

        # Hit the turn limit: call it a draw.
        return self._result(rules.max_turns, None, active, eliminated, reshuffles, bust_info)

    def _result(self, n_turns, loser, active, eliminated, reshuffles, bust_info) -> dict:
        # Values are never None so reticulate converts columns to plain vectors.
        # winner: the other player heads-up, the last one standing under
        # elimination, and -1 for a multi-player single_loser game or a draw.
        if loser is None:
            winner = -1
        elif len(self.players) == 2:
            winner = 1 - loser
        elif len(active) == 1:
            winner = active[0]
        else:
            winner = -1
        return {
            "seed": self.seed,
            "first_seat": self.first_seat,
            "n_players": len(self.players),
            # loser: the player who busted last (heads-up: the only bust).
            # first_out: the first player to bust.
            "loser": -1 if loser is None else loser,
            "first_out": eliminated[0] if eliminated else -1,
            "winner": winner,
            "draw": loser is None,
            "n_turns": n_turns,
            "reshuffles": reshuffles,
            "bust_total": bust_info.get("bust_total", -1),
            "bust_card": bust_info.get("bust_card", ""),
            "forced": bust_info.get("forced", False),
            "elimination_order": ",".join(map(str, eliminated)),
        }
