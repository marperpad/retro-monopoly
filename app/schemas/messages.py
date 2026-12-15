from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class _ClientMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------- cliente -> servidor


class JoinMessage(_ClientMessage):
    """Primer mensaje obligatorio. Con player_id se reconecta a un jugador existente."""

    type: Literal["join"]
    name: str = Field(min_length=1, max_length=20)
    player_id: str | None = Field(default=None, max_length=64)


class StartMessage(_ClientMessage):
    type: Literal["start"]


class RollMessage(_ClientMessage):
    type: Literal["roll"]


class BuyMessage(_ClientMessage):
    type: Literal["buy"]


class DeclineMessage(_ClientMessage):
    type: Literal["decline"]


class PayJailMessage(_ClientMessage):
    type: Literal["pay_jail"]


class AnswerRetroMessage(_ClientMessage):
    """Una respuesta vacía equivale a pasar la pregunta."""

    type: Literal["answer_retro"]
    answer: str = Field(default="", max_length=500)


class EndTurnMessage(_ClientMessage):
    type: Literal["end_turn"]


class EndGameMessage(_ClientMessage):
    type: Literal["end_game"]


ClientMessage = Annotated[
    Union[
        JoinMessage,
        StartMessage,
        RollMessage,
        BuyMessage,
        DeclineMessage,
        PayJailMessage,
        AnswerRetroMessage,
        EndTurnMessage,
        EndGameMessage,
    ],
    Field(discriminator="type"),
]

client_message_adapter: TypeAdapter = TypeAdapter(ClientMessage)


# ---------------------------------------------------------------- servidor -> cliente


class JoinedMessage(BaseModel):
    type: Literal["joined"] = "joined"
    player_id: str
    room_code: str


class StateMessage(BaseModel):
    type: Literal["state"] = "state"
    state: dict[str, Any]


class ErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    message: str
