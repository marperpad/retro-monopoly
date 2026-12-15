import json
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from app.config import DATA_DIR

PROPERTY_TYPES = frozenset({"property", "railroad", "utility"})


@dataclass(frozen=True)
class Square:
    index: int
    name: str
    type: str
    price: int = 0
    rent: int = 0
    color: str | None = None
    amount: int = 0

    @property
    def is_buyable(self) -> bool:
        return self.type in PROPERTY_TYPES

    def to_dict(self) -> dict:
        return asdict(self)


class Board:
    def __init__(self, squares: list[Square]) -> None:
        if not squares:
            raise ValueError("El tablero no puede estar vacío.")
        for position, square in enumerate(squares):
            if square.index != position:
                raise ValueError(f"La casilla {square.name!r} tiene un índice incorrecto.")
        self._squares = tuple(squares)

    def __len__(self) -> int:
        return len(self._squares)

    def __getitem__(self, index: int) -> Square:
        return self._squares[index]

    @property
    def squares(self) -> tuple[Square, ...]:
        return self._squares

    def group(self, color: str) -> list[Square]:
        """Casillas de un mismo color."""
        return [s for s in self._squares if s.color == color]

    def of_type(self, square_type: str) -> list[Square]:
        return [s for s in self._squares if s.type == square_type]

    def to_list(self) -> list[dict]:
        return [s.to_dict() for s in self._squares]

    @classmethod
    def from_json(cls, path: Path) -> "Board":
        with path.open(encoding="utf-8") as file:
            raw = json.load(file)
        return cls([Square(**item) for item in raw])


@lru_cache
def load_board() -> Board:
    return Board.from_json(DATA_DIR / "board.json")
