"""Basic checks of the game engine rules.

Written with the standard-library `unittest` so they run without installing
anything:

    cd posts/2026-12-15-99-Card-Game-Strategy/python
    python3 -m unittest discover -s tests -v

`pytest tests` also works if pytest is installed.
"""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from py99.cards import RANKS, Card, Deck, full_deck  # noqa: E402
from py99.game import Game  # noqa: E402
from py99.player import GameState  # noqa: E402
from py99.rules import Rules  # noqa: E402
from py99.strategies import REGISTRY, Strategy, make_strategy  # noqa: E402
from py99 import tournament  # noqa: E402


def c(rank, suit="S"):
    return Card(rank, suit)


class FirstLegal(Strategy):
    """Plays the first legal card in hand: lets tests script a game exactly."""

    name = "FirstLegal"

    def choose(self, hand, state, rng):
        return self.legal(hand, state)[0]


def stacked(hands, extra=None):
    """Deck order that deals `hands` (one list per player) round-robin."""
    order = []
    for k in range(len(hands[0])):
        for h in hands:
            order.append(h[k])
    return order + (extra or [c("2", "H")] * 10)


class TestCardEffects(unittest.TestCase):
    def setUp(self):
        self.rules = Rules()

    def test_effects_at_50(self):
        expected = {
            "A": 51, "2": 52, "3": 53, "4": 54, "5": 45, "6": 56, "7": 57,
            "8": 58, "9": 50, "10": 40, "J": 50, "Q": 60, "K": 99,
        }
        for rank, total in expected.items():
            self.assertEqual(self.rules.apply(c(rank), 50), total, rank)

    def test_king_sets_99_from_anywhere(self):
        for t in (0, 13, 98, 99):
            self.assertEqual(self.rules.apply(c("K"), t), 99)

    def test_safe_cards(self):
        self.assertEqual(self.rules.safe_ranks, {"5", "9", "10", "J", "K"})
        self.assertEqual(sum(self.rules.is_safe(x) for x in full_deck()), 20)

    def test_legality_boundary(self):
        self.assertTrue(self.rules.is_legal(c("Q"), 89))
        self.assertFalse(self.rules.is_legal(c("Q"), 90))
        self.assertTrue(self.rules.is_legal(c("A"), 98))
        self.assertFalse(self.rules.is_legal(c("A"), 99))

    def test_floor_at_zero_option(self):
        self.assertEqual(Rules().apply(c("10"), 4), -6)
        self.assertEqual(Rules(floor_at_zero=True).apply(c("10"), 4), 0)

    def test_deck_is_standard(self):
        deck = full_deck()
        self.assertEqual(len(deck), 52)
        self.assertEqual(len(set(deck)), 52)
        self.assertEqual({x.rank for x in deck}, set(RANKS))


class TestGameFlow(unittest.TestCase):
    def test_forced_bust_loses(self):
        # Total starts at 95 and player 0 holds three Queens: nothing legal.
        deck = stacked([[c("Q")] * 3, [c("2")] * 3])
        g = Game([FirstLegal(), FirstLegal()], rules=Rules(start_total=95), deck_cards=deck)
        res = g.play()
        self.assertEqual(res["loser"], 0)
        self.assertEqual(res["winner"], 1)
        self.assertTrue(res["forced"])
        self.assertEqual(res["n_turns"], 1)
        self.assertEqual(res["bust_total"], 95)

    def test_bust_ends_game_and_total_tracks(self):
        # 90 -> +8 = 98 (P0) -> +2 = 100 bust (P1, forced: only 2s).
        deck = stacked([[c("8")] * 3, [c("2")] * 3])
        res = Game([FirstLegal(), FirstLegal()], rules=Rules(start_total=90), deck_cards=deck).play()
        self.assertEqual(res["loser"], 1)
        self.assertEqual(res["n_turns"], 2)

    def test_jack_reverses_with_three_players(self):
        deck = stacked([[c("J"), c("2"), c("2")], [c("3")] * 3, [c("4")] * 3])
        g = Game([FirstLegal()] * 3, deck_cards=deck)
        g.play()
        self.assertEqual(g.log[0]["seat"], 0)
        self.assertEqual(g.log[0]["total_after"], 0)  # Jack adds nothing
        self.assertEqual(g.log[1]["seat"], 2)  # direction reversed
        self.assertEqual(g.log[2]["seat"], 1)

    def test_jack_heads_up_plays_again(self):
        deck = stacked([[c("J"), c("2"), c("2")], [c("3")] * 3])
        g = Game([FirstLegal(), FirstLegal()], deck_cards=deck)
        g.play()
        self.assertEqual([t["seat"] for t in g.log[:3]], [0, 0, 1])

    def test_hand_refilled_after_play(self):
        deck = stacked([[c("2")] * 3, [c("3")] * 3])
        g = Game([FirstLegal(), FirstLegal()], deck_cards=deck)
        g.play()
        # The game ends on a bust, so every *non*-busting play was followed by a draw.
        loser = g.players[g.log[-1]["seat"]]
        self.assertEqual(len(loser.hand), 2)

    def test_reshuffle_when_deck_runs_out(self):
        g = Game(["random", "random"], seed=3)
        g.deck.cards = []
        discards, seen = [c("4"), c("7")], [c("4"), c("7")]
        p = g.players[0]
        self.assertEqual(g._draw_into(p, discards, seen), 1)
        self.assertEqual(len(p.hand), 1)
        self.assertEqual(discards, [])
        self.assertEqual(seen, [])  # reshuffled cards are unknown again
        self.assertEqual(len(g.deck), 1)

    def test_same_seed_same_game(self):
        a = Game(["random", "hoarder"], seed=11)
        b = Game(["random", "hoarder"], seed=11)
        self.assertEqual(a.play(), b.play())
        self.assertEqual(a.log, b.log)

    def test_common_random_numbers(self):
        # The deck depends on the seed only, not on who is playing.
        a = Game(["random", "hoarder"], seed=5)
        b = Game(["cautious", "lookahead"], seed=5)
        self.assertEqual(a.deck.cards, b.deck.cards)

    def test_elimination_mode(self):
        rules = Rules(bust_mode="elimination")
        res = Game(["random", "cautious", "hoarder"], rules=rules, seed=2).play()
        self.assertFalse(res["draw"])
        self.assertIn(res["winner"], (0, 1, 2))
        order = [int(s) for s in res["elimination_order"].split(",")]
        self.assertEqual(len(order), 2)
        self.assertNotIn(res["winner"], order)

    def test_elimination_is_the_default(self):
        self.assertEqual(Rules().bust_mode, "elimination")
        self.assertFalse(Rules().reset_total_on_elimination)

    def test_elimination_play_continues_then_heads_up_jack(self):
        # Total starts at 95. P0 holds three Queens and busts on turn 0, so
        # P0 is out and play carries on at 95. Two players remain, so P1's Jack
        # means P1 plays again, then play passes to P2.
        deck = stacked([[c("Q")] * 3, [c("J"), c("2"), c("2")], [c("3")] * 3])
        g = Game([FirstLegal()] * 3, rules=Rules(start_total=95), deck_cards=deck)
        res = g.play()
        self.assertEqual([t["seat"] for t in g.log[:4]], [0, 1, 1, 2])
        self.assertTrue(g.log[0]["busted"])
        self.assertEqual(g.log[1]["total_before"], 95)  # total carries on
        self.assertEqual(res["first_out"], 0)
        self.assertNotEqual(res["winner"], 0)
        self.assertEqual(res["elimination_order"].split(",")[0], "0")

    def test_total_after_elimination(self):
        # Start at 90: P0 plays an 8 (98), P1 holds only Queens and busts.
        # With the reset the total goes back to 90; without it, it stays 98.
        deck = stacked([[c("8")] * 3, [c("Q")] * 3, [c("A")] * 3])
        for reset, expected in ((True, 90), (False, 98)):
            rules = Rules(start_total=90, reset_total_on_elimination=reset)
            g = Game([FirstLegal()] * 3, rules=rules, deck_cards=list(deck))
            g.play()
            self.assertTrue(g.log[1]["busted"])
            self.assertEqual(g.log[2]["seat"], 2)  # play passes to the next player
            self.assertEqual(g.log[2]["total_before"], expected)

    def test_eliminated_player_never_plays_again(self):
        for seed in range(100):
            g = Game(["random", "hoarder", "aggressive", "lookahead"], seed=seed)
            res = g.play()
            order = [int(x) for x in res["elimination_order"].split(",")]
            self.assertEqual(len(order), 3)
            for k, t in enumerate(g.log):
                if t["busted"]:
                    later = {u["seat"] for u in g.log[k + 1:]}
                    self.assertNotIn(t["seat"], later)

    def test_single_loser_mode_still_available(self):
        rules = Rules(bust_mode="single_loser")
        res = Game(["random"] * 4, rules=rules, seed=4).play()
        self.assertEqual(len(res["elimination_order"].split(",")), 1)
        self.assertEqual(res["winner"], -1)

    def test_many_games_finish(self):
        for seed in range(200):
            res = Game(["random", "random", "random", "random"], seed=seed).play()
            self.assertFalse(res["draw"])
            self.assertIn(res["loser"], range(4))


class TestStrategies(unittest.TestCase):
    def state(self, total, seen=(), n_players=2):
        return GameState(total=total, direction=1, n_players=n_players, seen=tuple(seen), rules=Rules(), turn=0)

    def test_strategies_only_play_legal_cards(self):
        rng = random.Random(0)
        deck = full_deck()
        rules = Rules()
        specs = list(REGISTRY) + ["threshold:60", "threshold:95"]
        for _ in range(2000):
            total = rng.randint(0, 99)
            hand = rng.sample(deck, 3)
            if not any(rules.is_legal(x, total) for x in hand):
                continue
            for spec in specs:
                i = make_strategy(spec).choose(hand, self.state(total), rng)
                self.assertTrue(rules.is_legal(hand[i], total), (spec, total, hand))

    def test_cautious_and_aggressive(self):
        hand = [c("2"), c("10"), c("Q")]
        self.assertEqual(make_strategy("cautious").choose(hand, self.state(50), None), 1)
        self.assertEqual(make_strategy("aggressive").choose(hand, self.state(50), None), 2)

    def test_hoarder_saves_safe_cards_and_king(self):
        h = make_strategy("hoarder")
        self.assertEqual(h.choose([c("K"), c("3"), c("9")], self.state(50), None), 1)
        # At 98 only safe cards are legal; the King is spent last.
        self.assertEqual(h.choose([c("K"), c("Q"), c("9")], self.state(98), None), 2)
        self.assertEqual(h.choose([c("K"), c("Q"), c("8")], self.state(98), None), 0)

    def test_threshold_switches(self):
        t = make_strategy("threshold:80")
        hand = [c("K"), c("3"), c("Q")]
        self.assertEqual(t.choose(hand, self.state(50), None), 0)  # aggressive: King
        self.assertEqual(t.choose(hand, self.state(85), None), 2)  # hoarder: largest non-safe, Q
        self.assertEqual(t.choose(hand, self.state(92), None), 1)  # Q would bust, so 3
        self.assertEqual(t.label, "Threshold(80)")

    def test_king_dump(self):
        self.assertEqual(make_strategy("kingdump").choose([c("3"), c("K")], self.state(10), None), 1)

    def test_lookahead_prefers_pressure(self):
        # King -> 99 leaves the next player needing a safe card; 2 -> 52 does not.
        self.assertEqual(make_strategy("lookahead").choose([c("2"), c("K")], self.state(50), None), 1)

    def test_make_strategy_errors(self):
        with self.assertRaises(ValueError):
            make_strategy("bogus")


class TestTournament(unittest.TestCase):
    def test_columns_are_rectangular_and_none_free(self):
        out = tournament.round_robin(["random", "hoarder", "cautious"], n_decks=5, seed=1)
        lengths = {len(v) for v in out.values()}
        self.assertEqual(lengths, {6 * 5 * 2})  # 3 pairs + 3 self-play x 5 decks x 2 seatings
        out = tournament.round_robin(["random", "hoarder", "cautious"], n_decks=5, seed=1, include_self=False)
        self.assertEqual({len(v) for v in out.values()}, {3 * 5 * 2})
        for v in out.values():
            self.assertNotIn(None, v)

    def test_tables_one_winner_and_full_placing(self):
        out = tournament.tables(["random", "hoarder", "cautious", "aggressive"], n_decks=3, seed=1)
        places, winners, first_out = {}, {}, {}
        for g, place, won, fo in zip(out["game"], out["place"], out["won"], out["first_out"]):
            places.setdefault(g, []).append(place)
            winners[g] = winners.get(g, 0) + won
            first_out[g] = first_out.get(g, 0) + fo
        self.assertEqual(len(places), 3 * 4)
        for g in places:
            self.assertEqual(sorted(places[g]), [1, 2, 3, 4])
            self.assertEqual(winners[g], 1)
            self.assertEqual(first_out[g], 1)


if __name__ == "__main__":
    unittest.main()
