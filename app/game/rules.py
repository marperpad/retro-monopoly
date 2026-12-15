from app.game.board import Board, Square
from app.game.player import Player

GO_SALARY = 200
JAIL_POSITION = 10
JAIL_FINE = 50
MAX_JAIL_TURNS = 3
MAX_DOUBLES = 3

UTILITY_MULTIPLIERS = {1: 4, 2: 10}


def owns_full_set(board: Board, square: Square, owner_id: str, owners: dict[int, str]) -> bool:
    if square.color is None:
        return False
    return all(owners.get(s.index) == owner_id for s in board.group(square.color))


def _count_owned(board: Board, square_type: str, owner_id: str, owners: dict[int, str]) -> int:
    return sum(1 for s in board.of_type(square_type) if owners.get(s.index) == owner_id)


def calculate_rent(
    board: Board,
    square: Square,
    owner_id: str,
    owners: dict[int, str],
    dice_total: int,
) -> int:
    """Alquiler que paga quien cae en una casilla con dueño."""
    if square.type == "property":
        # Sin casas: el alquiler se duplica si el dueño tiene todo el color.
        if owns_full_set(board, square, owner_id, owners):
            return square.rent * 2
        return square.rent

    if square.type == "railroad":
        count = _count_owned(board, "railroad", owner_id, owners)
        return square.rent * (2 ** (count - 1))

    if square.type == "utility":
        count = _count_owned(board, "utility", owner_id, owners)
        return UTILITY_MULTIPLIERS[count] * dice_total

    return 0


def net_worth(board: Board, player: Player) -> int:
    return player.money + sum(board[i].price for i in player.properties)
