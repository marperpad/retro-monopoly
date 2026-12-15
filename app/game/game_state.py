import random
import uuid
from collections import deque
from enum import Enum

from app.game import rules
from app.game.board import Board, Square
from app.game.cards import Deck
from app.game.dice import DiceRoll, roll_dice
from app.game.player import TOKEN_COLORS, Player
from app.retro.questions import QuestionBank
from app.retro.summary import RetroAnswer, RetroSummary


class GameError(Exception):
    """Acción no permitida. El mensaje se puede mostrar al usuario."""


class Phase(str, Enum):
    LOBBY = "lobby"
    PLAYING = "playing"
    FINISHED = "finished"


class GameState:
    """Estado y reglas de una partida. No depende de la capa web."""

    def __init__(
        self,
        board: Board,
        deck: Deck,
        questions: QuestionBank,
        *,
        starting_money: int = 1500,
        min_players: int = 2,
        max_players: int = 8,
        rng: random.Random | None = None,
    ) -> None:
        self.board = board
        self.deck = deck
        self.questions = questions
        self.starting_money = starting_money
        self.min_players = min_players
        self.max_players = max_players
        self._rng = rng or random.SystemRandom()

        self.summary = RetroSummary()
        self.players: dict[str, Player] = {}
        self.order: list[str] = []
        self.host_id: str | None = None
        self.phase = Phase.LOBBY
        self.owners: dict[int, str] = {}
        self.winner_id: str | None = None
        self.turn_number = 0
        self.log: deque[str] = deque(maxlen=50)

        self._current_idx = 0
        self._rolled = False
        self._extra_roll = False
        self._doubles = 0
        self.last_roll: DiceRoll | None = None
        self.pending: dict | None = None

    # ------------------------------------------------------------------ consulta

    @property
    def current_player(self) -> Player | None:
        if self.phase != Phase.PLAYING or not self.order:
            return None
        return self.players[self.order[self._current_idx]]

    def active_players(self) -> list[Player]:
        return [self.players[pid] for pid in self.order if not self.players[pid].bankrupt]

    def _can_roll(self) -> bool:
        return not self._rolled or (self._extra_roll and self.pending is None)

    def allowed_actions(self) -> list[str]:
        """Acciones que el jugador en turno puede hacer ahora."""
        player = self.current_player
        if player is None:
            return []
        if self.pending:
            if self.pending["type"] == "buy":
                return ["buy", "decline"]
            return ["answer_retro"]

        actions: list[str] = []
        if self._can_roll():
            actions.append("roll")
            if player.in_jail and not self._rolled and player.money >= rules.JAIL_FINE:
                actions.append("pay_jail")
        if self._rolled and not self._extra_roll:
            actions.append("end_turn")
        return actions

    # --------------------------------------------------------------------- lobby

    def join(self, name: str, player_id: str | None = None) -> Player:
        """Añade un jugador nuevo o reconecta a uno existente."""
        if player_id and player_id in self.players:
            player = self.players[player_id]
            player.connected = True
            self._ensure_host()
            self._log(f"{player.name} se ha conectado.")
            return player

        if self.phase != Phase.LOBBY:
            raise GameError("La partida ya ha comenzado.")
        if len(self.players) >= self.max_players:
            raise GameError("La sala está llena.")
        name = name.strip()
        if not name:
            raise GameError("Escribe un nombre.")
        if any(p.name.lower() == name.lower() for p in self.players.values()):
            raise GameError("Ese nombre ya está en uso.")

        used_colors = {p.color for p in self.players.values()}
        color = next(c for c in TOKEN_COLORS if c not in used_colors)
        player = Player(
            id=uuid.uuid4().hex,
            name=name,
            color=color,
            money=self.starting_money,
        )
        self.players[player.id] = player
        self.order.append(player.id)
        self._ensure_host()
        self._log(f"{player.name} se ha unido a la sala.")
        return player

    def set_connected(self, player_id: str, connected: bool) -> None:
        player = self.players.get(player_id)
        if player is None:
            return
        player.connected = connected
        if not connected:
            self._log(f"{player.name} se ha desconectado.")
            self._ensure_host()
            if self.current_player is player:
                self._next_turn()

    def start(self, player_id: str) -> None:
        if player_id != self.host_id:
            raise GameError("Solo el anfitrión puede empezar la partida.")
        if self.phase != Phase.LOBBY:
            raise GameError("La partida ya ha comenzado.")

        for pid in [pid for pid in self.order if not self.players[pid].connected]:
            del self.players[pid]
            self.order.remove(pid)
        if len(self.players) < self.min_players:
            raise GameError(f"Se necesitan al menos {self.min_players} jugadores conectados.")

        self._rng.shuffle(self.order)
        self.phase = Phase.PLAYING
        self._current_idx = 0
        self._reset_turn()
        self.turn_number = 1
        self._log("¡Comienza la partida!")
        self._log(f"Turno de {self.current_player.name}.")

    # --------------------------------------------------------------------- turno

    def roll(self, player_id: str) -> None:
        player = self._require_turn(player_id)
        if not self._can_roll():
            raise GameError("No puedes tirar los dados ahora.")

        roll = roll_dice(self._rng)
        self.last_roll = roll
        self._rolled = True
        self._extra_roll = False
        self._log(f"{player.name} saca {roll.d1} y {roll.d2}.")

        if player.in_jail:
            self._roll_in_jail(player, roll)
        else:
            if roll.is_double:
                self._doubles += 1
                if self._doubles >= rules.MAX_DOUBLES:
                    self._log(f"{player.name} saca dobles tres veces seguidas.")
                    self._send_to_jail(player)
                    return
                self._extra_roll = True
            self._advance(player, roll.total)
            self._resolve_square(player)

        if player.bankrupt and self.phase == Phase.PLAYING:
            self._next_turn()

    def pay_jail(self, player_id: str) -> None:
        player = self._require_turn(player_id)
        if not player.in_jail or self._rolled:
            raise GameError("No puedes pagar la fianza ahora.")
        if player.money < rules.JAIL_FINE:
            raise GameError("No tienes dinero para pagar la fianza.")
        player.money -= rules.JAIL_FINE
        player.in_jail = False
        player.jail_turns = 0
        self._log(f"{player.name} paga {rules.JAIL_FINE} y sale de la cárcel.")

    def buy(self, player_id: str) -> None:
        player = self._require_turn(player_id)
        square = self._pending_square("buy")
        if player.money < square.price:
            raise GameError("No tienes dinero suficiente.")
        player.money -= square.price
        player.properties.append(square.index)
        player.properties.sort()
        self.owners[square.index] = player.id
        self.pending = None
        self._log(f"{player.name} compra {square.name} por {square.price}.")

    def decline(self, player_id: str) -> None:
        player = self._require_turn(player_id)
        square = self._pending_square("buy")
        self.pending = None
        self._log(f"{player.name} no compra {square.name}.")

    def answer_retro(self, player_id: str, answer: str) -> None:
        """Registra la respuesta. Una respuesta vacía equivale a pasar."""
        player = self._require_turn(player_id)
        if not self.pending or self.pending["type"] != "retro":
            raise GameError("No hay ninguna pregunta de retro pendiente.")

        question = self.pending["question"]
        answer = answer.strip()
        if answer:
            self.summary.add(
                RetroAnswer(
                    player_id=player.id,
                    player_name=player.name,
                    question_id=question["id"],
                    category=question["category"],
                    question=question["text"],
                    answer=answer,
                    turn=self.turn_number,
                )
            )
            self._log(f"{player.name} responde la pregunta de retro.")
        else:
            self._log(f"{player.name} pasa la pregunta de retro.")
        self.pending = None

    def end_turn(self, player_id: str) -> None:
        self._require_turn(player_id)
        if not self._rolled:
            raise GameError("Tira los dados antes de terminar el turno.")
        if self.pending:
            raise GameError("Resuelve la acción pendiente antes de terminar el turno.")
        if self._extra_roll:
            raise GameError("Sacaste dobles: tira otra vez.")
        self._next_turn()

    def end_game(self, player_id: str) -> None:
        """El anfitrión cierra la partida. Gana quien tiene más patrimonio."""
        if player_id != self.host_id:
            raise GameError("Solo el anfitrión puede terminar la partida.")
        if self.phase != Phase.PLAYING:
            raise GameError("La partida no está en curso.")
        ranking = sorted(
            self.active_players(),
            key=lambda p: rules.net_worth(self.board, p),
            reverse=True,
        )
        self.pending = None
        self.phase = Phase.FINISHED
        self.winner_id = ranking[0].id
        self._log(f"Partida terminada. Gana {ranking[0].name} por patrimonio.")

    # ------------------------------------------------------------ lógica interna

    def _log(self, message: str) -> None:
        self.log.append(message)

    def _ensure_host(self) -> None:
        host = self.players.get(self.host_id) if self.host_id else None
        if host is not None and host.connected:
            return
        for pid in self.order:
            if self.players[pid].connected:
                self.host_id = pid
                return

    def _reset_turn(self) -> None:
        self._rolled = False
        self._extra_roll = False
        self._doubles = 0
        self.pending = None

    def _require_turn(self, player_id: str) -> Player:
        if self.phase != Phase.PLAYING:
            raise GameError("La partida no está en curso.")
        player = self.current_player
        if player is None or player.id != player_id:
            raise GameError("No es tu turno.")
        return player

    def _pending_square(self, pending_type: str) -> Square:
        if not self.pending or self.pending["type"] != pending_type:
            raise GameError("No hay ninguna acción pendiente de ese tipo.")
        return self.board[self.pending["square"]]

    def _next_turn(self) -> None:
        if self.phase != Phase.PLAYING:
            return
        self._reset_turn()
        count = len(self.order)
        # Primero busca jugadores conectados; si no hay, cualquiera que siga en juego.
        for require_connected in (True, False):
            for step in range(1, count + 1):
                idx = (self._current_idx + step) % count
                candidate = self.players[self.order[idx]]
                if candidate.bankrupt or (require_connected and not candidate.connected):
                    continue
                self._current_idx = idx
                self.turn_number += 1
                self._log(f"Turno de {candidate.name}.")
                return

    def _roll_in_jail(self, player: Player, roll: DiceRoll) -> None:
        if roll.is_double:
            player.in_jail = False
            player.jail_turns = 0
            self._log(f"{player.name} sale de la cárcel con dobles.")
        else:
            player.jail_turns += 1
            if player.jail_turns < rules.MAX_JAIL_TURNS:
                self._log(f"{player.name} sigue en la cárcel.")
                return
            self._log(f"{player.name} paga la fianza tras tres intentos.")
            if not self._charge(player, rules.JAIL_FINE, None):
                return
            player.in_jail = False
            player.jail_turns = 0

        self._advance(player, roll.total)
        self._resolve_square(player)

    def _advance(self, player: Player, steps: int) -> None:
        self._move_forward_to(player, (player.position + steps) % len(self.board))

    def _move_forward_to(self, player: Player, target: int) -> None:
        if target < player.position:
            player.money += rules.GO_SALARY
            self._log(f"{player.name} pasa por la Salida y cobra {rules.GO_SALARY}.")
        player.position = target

    def _send_to_jail(self, player: Player) -> None:
        player.position = rules.JAIL_POSITION
        player.in_jail = True
        player.jail_turns = 0
        self._extra_roll = False
        self._doubles = 0
        self.pending = None
        self._log(f"{player.name} va a la cárcel.")

    def _resolve_square(self, player: Player) -> None:
        square = self.board[player.position]
        self._log(f"{player.name} cae en {square.name}.")

        if square.is_buyable:
            self._resolve_property(player, square)
        elif square.type == "tax":
            self._log(f"{player.name} paga {square.amount} de impuestos.")
            self._charge(player, square.amount, None)
        elif square.type == "chance":
            self._draw_chance(player)
        elif square.type == "retro":
            question = self.questions.next_question()
            self.pending = {
                "type": "retro",
                "square": square.index,
                "question": question.to_dict(),
            }
        elif square.type == "go_to_jail":
            self._send_to_jail(player)

    def _resolve_property(self, player: Player, square: Square) -> None:
        owner_id = self.owners.get(square.index)
        if owner_id is None:
            if player.money >= square.price:
                self.pending = {"type": "buy", "square": square.index}
            else:
                self._log(f"{player.name} no tiene dinero para comprar {square.name}.")
            return
        if owner_id == player.id:
            return

        owner = self.players[owner_id]
        dice_total = self.last_roll.total if self.last_roll else 7
        rent = rules.calculate_rent(self.board, square, owner_id, self.owners, dice_total)
        self._log(f"{player.name} paga {rent} de alquiler a {owner.name}.")
        self._charge(player, rent, owner)

    def _draw_chance(self, player: Player) -> None:
        card = self.deck.draw()
        self._log(f"Suerte: {card.text}")

        match card.action:
            case "money":
                if card.value >= 0:
                    player.money += card.value
                else:
                    self._charge(player, -card.value, None)
            case "move_to":
                self._move_forward_to(player, card.value)
                self._resolve_square(player)
            case "move_back":
                player.position = (player.position - card.value) % len(self.board)
                self._resolve_square(player)
            case "go_to_jail":
                self._send_to_jail(player)
            case "collect_each":
                for other in self.active_players():
                    if other is not player and self.phase == Phase.PLAYING:
                        self._charge(other, card.value, player)
            case "pay_each":
                for other in self.active_players():
                    if other is player or self.phase != Phase.PLAYING:
                        continue
                    if not self._charge(player, card.value, other):
                        break

    def _charge(self, player: Player, amount: int, creditor: Player | None) -> bool:
        """Cobra al jugador. Si no puede pagar, quiebra. Devuelve True si pagó."""
        if player.money >= amount:
            player.money -= amount
            if creditor is not None:
                creditor.money += amount
            return True
        self._declare_bankrupt(player, creditor)
        return False

    def _declare_bankrupt(self, player: Player, creditor: Player | None) -> None:
        if creditor is not None:
            creditor.money += player.money
            for index in player.properties:
                self.owners[index] = creditor.id
                creditor.properties.append(index)
            creditor.properties.sort()
            self._log(f"{player.name} quiebra. Sus bienes pasan a {creditor.name}.")
        else:
            for index in player.properties:
                self.owners.pop(index, None)
            self._log(f"{player.name} quiebra. Sus propiedades vuelven al banco.")

        player.money = 0
        player.properties = []
        player.bankrupt = True
        player.in_jail = False

        if self.current_player is player:
            self._extra_roll = False
            self.pending = None
        self._check_winner()

    def _check_winner(self) -> None:
        active = self.active_players()
        if self.phase == Phase.PLAYING and len(active) == 1:
            self.phase = Phase.FINISHED
            self.winner_id = active[0].id
            self.pending = None
            self._log(f"¡{active[0].name} gana la partida!")

    # ------------------------------------------------------------ serialización

    def _player_dict(self, player: Player) -> dict:
        data = player.to_dict()
        data["net_worth"] = rules.net_worth(self.board, player)
        data["is_host"] = player.id == self.host_id
        return data

    def to_dict(self) -> dict:
        current = self.current_player
        return {
            "phase": self.phase.value,
            "host_id": self.host_id,
            "min_players": self.min_players,
            "max_players": self.max_players,
            "players": [self._player_dict(self.players[pid]) for pid in self.order],
            "current_player_id": current.id if current else None,
            "owners": {str(index): pid for index, pid in self.owners.items()},
            "last_roll": self.last_roll.to_dict() if self.last_roll else None,
            "extra_roll": self._extra_roll,
            "pending": self.pending,
            "allowed_actions": self.allowed_actions(),
            "turn_number": self.turn_number,
            "winner_id": self.winner_id,
            "log": list(self.log),
            "retro_summary": (
                self.summary.to_dict() if self.phase == Phase.FINISHED else None
            ),
        }
