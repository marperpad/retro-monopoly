import { GameSocket } from './socket.js';
import { buildBoard, updateBoard } from './board.js';
import * as ui from './ui.js';

const NAME_KEY = 'retro.name';
const playerKey = (code) => `retro.player.${code}`;

const page = document.body.dataset.page;
if (page === 'home') initHome();
else if (page === 'game') initGame();

// ------------------------------------------------------------------- inicio

async function errorDetail(response, fallback) {
  try {
    const body = await response.json();
    return typeof body.detail === 'string' ? body.detail : fallback;
  } catch {
    return fallback;
  }
}

function initHome() {
  const errorNode = document.getElementById('home-error');
  const createBtn = document.getElementById('create-btn');
  const joinForm = document.getElementById('join-form');
  const codeInput = document.getElementById('join-code');

  createBtn.addEventListener('click', async () => {
    errorNode.textContent = '';
    createBtn.disabled = true;
    try {
      const response = await fetch('/api/rooms', { method: 'POST' });
      if (!response.ok) {
        throw new Error(await errorDetail(response, 'No se pudo crear la sala.'));
      }
      const { code } = await response.json();
      location.href = `/room/${code}`;
    } catch (error) {
      errorNode.textContent = error.message || 'No se pudo crear la sala.';
      createBtn.disabled = false;
    }
  });

  joinForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    errorNode.textContent = '';
    const code = codeInput.value.trim().toUpperCase();
    if (!/^[A-Z0-9]{5}$/.test(code)) {
      errorNode.textContent = 'El código tiene 5 caracteres.';
      return;
    }
    try {
      const response = await fetch(`/api/rooms/${encodeURIComponent(code)}`);
      if (!response.ok) {
        throw new Error(await errorDetail(response, 'No se pudo comprobar la sala.'));
      }
      location.href = `/room/${code}`;
    } catch (error) {
      errorNode.textContent = error.message || 'No se pudo comprobar la sala.';
    }
  });
}

// ------------------------------------------------------------------ partida

async function initGame() {
  const roomCode = document.body.dataset.roomCode;
  const context = { roomCode };
  let squares = [];
  let joined = false;

  try {
    const response = await fetch('/api/board');
    if (!response.ok) throw new Error();
    squares = await response.json();
  } catch {
    ui.showToast('No se pudo cargar el tablero. Recarga la página.', 'error');
    return;
  }
  buildBoard(document.getElementById('board'), squares);

  const socket = new GameSocket({
    roomCode,
    onMessage: handleMessage,
    onStatus: handleStatus,
  });

  const handlers = {
    roll: () => socket.send('roll'),
    buy: () => socket.send('buy'),
    decline: () => socket.send('decline'),
    payJail: () => socket.send('pay_jail'),
    endTurn: () => socket.send('end_turn'),
    answerRetro: (answer) => socket.send('answer_retro', { answer }),
    endGame: () => {
      if (confirm('¿Terminar la partida para todos? Ganará quien tenga más patrimonio.')) {
        socket.send('end_game');
      }
    },
  };

  const lobbyHandlers = {
    roomCode,
    onStart: () => socket.send('start'),
    onCopy: copyLink,
  };

  function connect(name) {
    ui.setNameError('');
    joined = false;
    socket.connect({ name, playerId: localStorage.getItem(playerKey(roomCode)) });
  }

  function handleMessage(message) {
    switch (message.type) {
      case 'joined':
        joined = true;
        localStorage.setItem(playerKey(roomCode), message.player_id);
        break;
      case 'state':
        render(message.state);
        break;
      case 'error':
        if (!joined) {
          socket.close();
          ui.prefillName(localStorage.getItem(NAME_KEY));
          ui.setNameError(message.message);
          ui.showScreen('name');
        } else {
          ui.resetPending();
          ui.showToast(message.message, 'error');
        }
        break;
    }
  }

  function handleStatus(status, code) {
    ui.setConnectionStatus(status);
    if (status === 'connecting' || status === 'reconnecting') ui.resetMoneyTracking();
    if (status !== 'closed') return;
    const reasons = {
      4404: 'La sala ya no existe. Volviendo al inicio…',
      1001: 'La sala ha expirado. Volviendo al inicio…',
      4403: 'Origen no permitido.',
      4000: 'Esta partida se abrió en otra pestaña.',
    };
    if (reasons[code]) ui.showToast(reasons[code], 'error');
    if (code === 4404 || code === 1001) setTimeout(() => (location.href = '/'), 3000);
  }

  function render(state) {
    const meId = socket.playerId;
    ui.trackMoney(state);
    if (state.phase === 'lobby') {
      ui.showScreen('lobby');
      ui.renderLobby(state, meId, lobbyHandlers);
    } else if (state.phase === 'playing') {
      ui.showScreen('game');
      updateBoard(state);
      ui.renderGame(state, meId, squares, handlers, context);
    } else {
      ui.showScreen('end');
      ui.renderEnd(state, context);
    }
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(location.href);
      ui.showToast('Enlace copiado.');
    } catch {
      ui.showToast(`Comparte este enlace: ${location.href}`);
    }
  }

  document.getElementById('name-room-code').textContent = roomCode;
  document.getElementById('name-form').addEventListener('submit', (event) => {
    event.preventDefault();
    const name = document.getElementById('name-input').value.trim();
    if (!name) return;
    localStorage.setItem(NAME_KEY, name);
    connect(name);
  });

  const savedName = localStorage.getItem(NAME_KEY);
  if (savedName) {
    ui.showScreen('loading');
    connect(savedName);
  } else {
    ui.showScreen('name');
  }
}
