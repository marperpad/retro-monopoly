import asyncio
import json
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import STATIC_DIR, TEMPLATES_DIR, get_settings
from app.game.board import load_board
from app.game.game_state import GameError
from app.rooms.connection_manager import ConnectionManager
from app.rooms.room_manager import Room, RoomLimitError, RoomManager
from app.schemas.messages import (
    AnswerRetroMessage,
    BuyMessage,
    DeclineMessage,
    EndGameMessage,
    EndTurnMessage,
    ErrorMessage,
    JoinedMessage,
    JoinMessage,
    PayJailMessage,
    RollMessage,
    StartMessage,
    StateMessage,
    client_message_adapter,
)

settings = get_settings()
connections = ConnectionManager()
rooms = RoomManager(settings)
templates = Jinja2Templates(directory=TEMPLATES_DIR)

JOIN_TIMEOUT_SECONDS = 15
MAX_MESSAGE_CHARS = 4096
CLEANUP_INTERVAL_SECONDS = 60


async def _cleanup_loop() -> None:
    while True:
        await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)
        for code in rooms.expired_codes():
            await connections.close_room(code)
            rooms.delete(code)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(_cleanup_loop())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(
    title="Retro Monopoly",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------------------------------------------------------------------- HTTP


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/")
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")


@app.get("/room/{code}")
async def room_page(request: Request, code: str):
    room = rooms.get(code)
    if room is None:
        return RedirectResponse("/")
    return templates.TemplateResponse(request, "game.html", {"room_code": room.code})


@app.post("/api/rooms", status_code=201)
async def create_room() -> dict:
    try:
        room = rooms.create_room()
    except RoomLimitError:
        raise HTTPException(status_code=503, detail="Hay demasiadas salas activas.")
    return {"code": room.code}


@app.get("/api/rooms/{code}")
async def room_info(code: str) -> dict:
    room = rooms.get(code)
    if room is None:
        raise HTTPException(status_code=404, detail="La sala no existe.")
    return {
        "code": room.code,
        "phase": room.game.phase.value,
        "players": len(room.game.players),
    }


@app.get("/api/board")
async def board() -> list[dict]:
    return load_board().to_list()


# ----------------------------------------------------------------- WebSocket


def _origin_allowed(websocket: WebSocket) -> bool:
    if "*" in settings.origins:
        return True
    return websocket.headers.get("origin") in settings.origins


async def _broadcast_state(room: Room) -> None:
    message = StateMessage(state=room.game.to_dict())
    await connections.broadcast(room.code, message.model_dump())


async def _send_error(websocket: WebSocket, text: str) -> None:
    await connections.send(websocket, ErrorMessage(message=text).model_dump())


async def _join(websocket: WebSocket, room: Room) -> str | None:
    """Espera el mensaje de unión y registra al jugador. Devuelve su id o None."""
    try:
        text = await asyncio.wait_for(websocket.receive_text(), JOIN_TIMEOUT_SECONDS)
        if len(text) > MAX_MESSAGE_CHARS:
            raise ValueError
        message = client_message_adapter.validate_python(json.loads(text))
    except (asyncio.TimeoutError, ValueError):
        await _send_error(websocket, "Mensaje de unión inválido.")
        return None

    if not isinstance(message, JoinMessage):
        await _send_error(websocket, "Primero debes unirte a la sala.")
        return None

    try:
        player = room.game.join(message.name, message.player_id)
    except GameError as exc:
        await _send_error(websocket, str(exc))
        return None

    await connections.connect(room.code, player.id, websocket)
    joined = JoinedMessage(player_id=player.id, room_code=room.code)
    await connections.send(websocket, joined.model_dump())
    return player.id


def _apply(room: Room, player_id: str, message) -> None:
    game = room.game
    match message:
        case JoinMessage():
            raise GameError("Ya estás en la sala.")
        case StartMessage():
            game.start(player_id)
        case RollMessage():
            game.roll(player_id)
        case BuyMessage():
            game.buy(player_id)
        case DeclineMessage():
            game.decline(player_id)
        case PayJailMessage():
            game.pay_jail(player_id)
        case AnswerRetroMessage():
            game.answer_retro(player_id, message.answer)
        case EndTurnMessage():
            game.end_turn(player_id)
        case EndGameMessage():
            game.end_game(player_id)


async def _handle_message(room: Room, player_id: str, text: str, websocket: WebSocket) -> None:
    try:
        if len(text) > MAX_MESSAGE_CHARS:
            raise ValueError
        message = client_message_adapter.validate_python(json.loads(text))
    except ValueError:
        await _send_error(websocket, "Mensaje inválido.")
        return

    try:
        _apply(room, player_id, message)
    except GameError as exc:
        await _send_error(websocket, str(exc))
        return
    await _broadcast_state(room)


@app.websocket("/ws/{code}")
async def websocket_endpoint(websocket: WebSocket, code: str) -> None:
    await websocket.accept()

    if not _origin_allowed(websocket):
        await websocket.close(code=4403)
        return

    room = rooms.get(code)
    if room is None:
        await _send_error(websocket, "La sala no existe.")
        await websocket.close(code=4404)
        return

    player_id: str | None = None
    try:
        player_id = await _join(websocket, room)
        if player_id is None:
            await websocket.close(code=4400)
            return
        room.touch()
        await _broadcast_state(room)

        while True:
            text = await websocket.receive_text()
            room.touch()
            await _handle_message(room, player_id, text, websocket)
    except WebSocketDisconnect:
        pass
    finally:
        if player_id and connections.disconnect(room.code, player_id, websocket):
            room.game.set_connected(player_id, False)
            await _broadcast_state(room)
