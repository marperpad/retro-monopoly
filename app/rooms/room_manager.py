import secrets
import time
from dataclasses import dataclass, field

from app.config import Settings
from app.game.board import load_board
from app.game.cards import load_deck
from app.game.game_state import GameState
from app.retro.questions import load_questions

# Sin letras ni números ambiguos (0/O, 1/I).
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 5
MAX_ROOMS = 200


class RoomLimitError(Exception):
    """Se alcanzó el número máximo de salas simultáneas."""


@dataclass
class Room:
    code: str
    game: GameState
    last_activity: float = field(default_factory=time.monotonic)

    def touch(self) -> None:
        self.last_activity = time.monotonic()


class RoomManager:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._rooms: dict[str, Room] = {}

    def __len__(self) -> int:
        return len(self._rooms)

    def create_room(self) -> Room:
        if len(self._rooms) >= MAX_ROOMS:
            raise RoomLimitError()
        code = self._new_code()
        game = GameState(
            load_board(),
            load_deck("chance"),
            load_questions(),
            starting_money=self._settings.starting_money,
            min_players=self._settings.min_players,
            max_players=self._settings.max_players,
        )
        room = Room(code=code, game=game)
        self._rooms[code] = room
        return room

    def get(self, code: str) -> Room | None:
        return self._rooms.get(code.strip().upper())

    def delete(self, code: str) -> None:
        self._rooms.pop(code, None)

    def expired_codes(self) -> list[str]:
        limit = self._settings.room_ttl_minutes * 60
        now = time.monotonic()
        return [code for code, room in self._rooms.items() if now - room.last_activity > limit]

    def _new_code(self) -> str:
        while True:
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            if code not in self._rooms:
                return code
