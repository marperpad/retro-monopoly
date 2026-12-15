// Códigos de cierre tras los cuales no se debe reintentar la conexión:
// 1001 sala expirada, 4000 sesión abierta en otra pestaña, 4400 unión rechazada,
// 4403 origen no permitido, 4404 sala inexistente.
const FATAL_CODES = new Set([1001, 4000, 4400, 4403, 4404]);
const MAX_RETRY_DELAY_MS = 10000;

export class GameSocket {
  constructor({ roomCode, onMessage, onStatus }) {
    this.roomCode = roomCode;
    this.onMessage = onMessage;
    this.onStatus = onStatus;
    this.name = null;
    this.playerId = null;
    this.ws = null;
    this.attempts = 0;
    this.retryTimer = null;
    this.closedByUser = false;
  }

  connect({ name, playerId }) {
    this.close();
    this.name = name;
    this.playerId = playerId || null;
    this.closedByUser = false;
    this.attempts = 0;
    this.#open();
  }

  send(type, payload = {}) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type, ...payload }));
      return true;
    }
    return false;
  }

  close() {
    this.closedByUser = true;
    clearTimeout(this.retryTimer);
    if (this.ws) {
      const ws = this.ws;
      this.ws = null;
      ws.close();
    }
  }

  #url() {
    const protocol = location.protocol === 'https:' ? 'wss' : 'ws';
    return `${protocol}://${location.host}/ws/${encodeURIComponent(this.roomCode)}`;
  }

  #open() {
    this.onStatus('connecting');
    const ws = new WebSocket(this.#url());
    this.ws = ws;

    ws.onopen = () => {
      if (this.ws !== ws) return;
      this.attempts = 0;
      const join = { type: 'join', name: this.name };
      if (this.playerId) join.player_id = this.playerId;
      ws.send(JSON.stringify(join));
      this.onStatus('open');
    };

    ws.onmessage = (event) => {
      if (this.ws !== ws) return;
      let data;
      try {
        data = JSON.parse(event.data);
      } catch {
        return;
      }
      if (data.type === 'joined') this.playerId = data.player_id;
      this.onMessage(data);
    };

    ws.onclose = (event) => {
      if (this.ws !== ws) return;
      this.ws = null;
      if (this.closedByUser || FATAL_CODES.has(event.code)) {
        this.onStatus('closed', event.code);
        return;
      }
      this.onStatus('reconnecting');
      const delay = Math.min(1000 * 2 ** this.attempts, MAX_RETRY_DELAY_MS);
      this.attempts += 1;
      this.retryTimer = setTimeout(() => this.#open(), delay);
    };
  }
}
