import random
from dataclasses import dataclass


@dataclass(frozen=True)
class DiceRoll:
    d1: int
    d2: int

    @property
    def total(self) -> int:
        return self.d1 + self.d2

    @property
    def is_double(self) -> bool:
        return self.d1 == self.d2

    def to_dict(self) -> dict:
        return {
            "d1": self.d1,
            "d2": self.d2,
            "total": self.total,
            "is_double": self.is_double,
        }


_default_rng = random.SystemRandom()


def roll_dice(rng: random.Random | None = None) -> DiceRoll:
    rng = rng or _default_rng
    return DiceRoll(rng.randint(1, 6), rng.randint(1, 6))
