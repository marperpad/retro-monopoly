import json
import random
from dataclasses import dataclass

from app.config import DATA_DIR

# Acciones válidas: money, move_to, move_back, go_to_jail, collect_each, pay_each


@dataclass(frozen=True)
class Card:
    text: str
    action: str
    value: int = 0


class Deck:
    """Mazo que se baraja y se reinicia al agotarse."""

    def __init__(self, cards: list[Card], rng: random.Random | None = None) -> None:
        if not cards:
            raise ValueError("El mazo no puede estar vacío.")
        self._rng = rng or random.SystemRandom()
        self._cards = list(cards)
        self._rng.shuffle(self._cards)
        self._next = 0

    def draw(self) -> Card:
        if self._next >= len(self._cards):
            self._rng.shuffle(self._cards)
            self._next = 0
        card = self._cards[self._next]
        self._next += 1
        return card


def load_deck(name: str = "chance", rng: random.Random | None = None) -> Deck:
    with (DATA_DIR / "cards.json").open(encoding="utf-8") as file:
        raw = json.load(file)
    return Deck([Card(**item) for item in raw[name]], rng)
