"""Many games at once, returned in a shape R can use directly.

Every function returns a *columnar* dict ({column: list}) with no None
values, so on the R side `tibble::as_tibble(lapply(x, unlist))` gives a tidy
data frame with one row per game (or per player-game for `tables`).

Fairness (section 2c of the post):
  * seat rotation: each shuffled deck is played once with each seating order;
  * common random numbers: deck d uses seed `seed + d` in every matchup, so
    all matchups face the same set of shuffled decks.
"""

from __future__ import annotations

import random
from itertools import combinations, combinations_with_replacement
from typing import Sequence

from .cards import full_deck
from .game import Game
from .rules import Rules
from .strategies import make_strategy


def _columns(rows: list[dict]) -> dict[str, list]:
    if not rows:
        return {}
    return {k: [r[k] for r in rows] for k in rows[0]}


def _rules(rules: Rules | dict | None) -> Rules:
    if rules is None:
        return Rules()
    if isinstance(rules, dict):  # an R named list arrives as a dict
        return Rules(**rules)
    return rules


def head_to_head(spec_a: str, spec_b: str, n_decks: int = 1000, seed: int = 99, rules=None) -> dict:
    """Two strategies, `n_decks` decks, each deck played with both seatings."""
    rules = _rules(rules)
    label_a = make_strategy(spec_a).label
    label_b = make_strategy(spec_b).label
    rows = []
    for d in range(int(n_decks)):
        deck_seed = int(seed) + d
        for first in (0, 1):  # seat 0 is always A; vary who leads
            res = Game([spec_a, spec_b], rules=rules, seed=deck_seed, first_seat=first).play()
            labels = (label_a, label_b)
            rows.append(
                {
                    "deck": d,
                    "strategy_a": label_a,
                    "strategy_b": label_b,
                    "first": labels[first],
                    "winner": labels[res["winner"]] if res["winner"] >= 0 else "",
                    "a_won": res["winner"] == 0,
                    "a_first": first == 0,
                    "draw": res["draw"],
                    "n_turns": res["n_turns"],
                    "reshuffles": res["reshuffles"],
                    "bust_total": res["bust_total"],
                    "bust_card": res["bust_card"],
                    "forced": res["forced"],
                }
            )
    return _columns(rows)


def round_robin(
    specs: Sequence[str], n_decks: int = 1000, seed: int = 99, rules=None, include_self: bool = True
) -> dict:
    """Every pair of strategies, head to head.

    With include_self (the default) each strategy also plays a copy of itself.
    Those games carry no information about which rule is stronger, but since
    the rule is identical on both sides they isolate the first-player
    advantage for that rule.
    """
    pairs = combinations_with_replacement if include_self else combinations
    out: dict[str, list] = {}
    for a, b in pairs(list(specs), 2):
        part = head_to_head(a, b, n_decks=n_decks, seed=seed, rules=rules)
        for k, v in part.items():
            out.setdefault(k, []).extend(v)
    return out


def tables(specs: Sequence[str], n_decks: int = 1000, seed: int = 99, rules=None) -> dict:
    """Multi-player tables (one seat per spec), every cyclic seat rotation.

    Returns one row per player per game. Under elimination (the default)
    `place` runs from 1 (last one standing) to n (first out); `won` and
    `first_out` flag the two ends. Under single_loser only the buster gets a
    place (n), everyone else gets -1.
    """
    rules = _rules(rules)
    specs = list(specs)
    n = len(specs)
    labels = [make_strategy(s).label for s in specs]
    rows = []
    game_id = 0
    for d in range(int(n_decks)):
        deck_seed = int(seed) + d
        for shift in range(n):
            seating = [(j + shift) % n for j in range(n)]  # seat -> spec index
            res = Game([specs[j] for j in seating], rules=rules, seed=deck_seed).play()
            order = [int(s) for s in res["elimination_order"].split(",") if s != ""]
            for seat, j in enumerate(seating):
                if seat in order:  # busted: last place is the first to bust
                    place = n - order.index(seat)
                else:
                    place = 1 if res["winner"] == seat else -1  # -1: survived, no place
                rows.append(
                    {
                        "game": game_id,
                        "deck": d,
                        "seat": seat,
                        "strategy": labels[j],
                        "won": res["winner"] == seat,
                        "first_out": res["first_out"] == seat,
                        "place": place,
                        "draw": res["draw"],
                        "n_turns": res["n_turns"],
                    }
                )
            game_id += 1
    return _columns(rows)


def example_game(specs: Sequence[str], seed: int = 99, rules=None) -> dict:
    """The turn-by-turn log of one game, for the traced-game plot."""
    game = Game(list(specs), rules=_rules(rules), seed=int(seed))
    game.play()
    return _columns(game.log)


def sample_stuck_rate(totals: Sequence[int], n_hands: int = 20000, seed: int = 99, rules=None) -> dict:
    """Monte Carlo check of the analytic stuck curve.

    For each total, deal `n_hands` random hands from a full deck and record
    the fraction with no legal card.
    """
    rules = _rules(rules)
    rng = random.Random(f"stuck-{seed}")
    deck = full_deck()
    out = {"total": [], "p_stuck": [], "n_hands": []}
    for t in totals:
        t = int(t)
        stuck = 0
        for _ in range(int(n_hands)):
            hand = rng.sample(deck, rules.hand_size)
            stuck += not any(rules.is_legal(c, t) for c in hand)
        out["total"].append(t)
        out["p_stuck"].append(stuck / int(n_hands))
        out["n_hands"].append(int(n_hands))
    return out
