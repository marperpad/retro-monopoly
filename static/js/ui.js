const $ = (id) => document.getElementById(id);

const STATUS_LABELS = {
  connecting: 'Conectando…',
  open: 'Conectado',
  reconnecting: 'Reconectando…',
  closed: 'Desconectado',
};
const SQUARE_ICONS = { railroad: '🚂', utility: '💡' };

/**
 * Crea un elemento. Los textos se insertan como nodos de texto, nunca como HTML,
 * así que es seguro usarlo con nombres y respuestas de otros jugadores.
 */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key === 'style') {
      for (const [name, v] of Object.entries(value)) node.style.setProperty(name, v);
    } else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

// ------------------------------------------------------------------ general

export function setText(id, text) {
  $(id).textContent = text;
}

export function showScreen(name) {
  document.querySelectorAll('[data-screen]').forEach((screen) => {
    screen.hidden = screen.dataset.screen !== name;
  });
  if (name !== 'game') lastPendingKey = '';
}

let toastTimer = null;
export function showToast(message, kind = 'info') {
  const toast = $('toast');
  toast.textContent = message;
  toast.className = `toast show ${kind}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('show'), 4000);
}

export function setConnectionStatus(status) {
  const node = $('conn-status');
  node.dataset.status = status;
  node.textContent = STATUS_LABELS[status] ?? status;
}

export function setNameError(message) {
  $('name-error').textContent = message;
}

export function prefillName(name) {
  $('name-input').value = name ?? '';
}

function playerBadges(player, meId) {
  return [
    player.is_host && el('span', { class: 'badge' }, 'Anfitrión'),
    player.id === meId && el('span', { class: 'badge' }, 'Tú'),
    !player.connected && el('span', { class: 'badge' }, 'Desconectado'),
    player.in_jail && el('span', { class: 'badge' }, 'En la cárcel'),
    player.bankrupt && el('span', { class: 'badge' }, 'Quiebra'),
  ];
}

// -------------------------------------------------------------------- lobby

export function renderLobby(state, meId, { roomCode, onStart, onCopy }) {
  setText('lobby-code', roomCode);
  $('copy-link-btn').onclick = onCopy;

  $('lobby-players').replaceChildren(
    ...state.players.map((player) =>
      el(
        'li',
        { class: player.connected ? '' : 'offline' },
        el('span', { class: 'dot', style: { '--color': player.color } }),
        el('strong', {}, player.name),
        playerBadges(player, meId),
      ),
    ),
  );

  const connected = state.players.filter((p) => p.connected).length;
  const isHost = meId === state.host_id;
  const startBtn = $('start-btn');
  startBtn.hidden = !isHost;
  startBtn.disabled = connected < state.min_players;
  startBtn.onclick = onStart;

  let hint;
  if (!isHost) hint = 'Esperando a que el anfitrión empiece la partida.';
  else if (connected < state.min_players) {
    hint = `Faltan jugadores. Mínimo ${state.min_players}.`;
  } else hint = 'Cuando estén todos, pulsa Empezar.';
  setText('lobby-hint', `${hint} (${state.players.length}/${state.max_players})`);
}

// ----------------------------------------------------- cambios de dinero

const DELTA_MS = 3500;
const lastMoney = new Map(); // id de jugador -> dinero en el estado anterior
const deltas = new Map(); // id de jugador -> { amount, at }

function pruneDeltas() {
  const now = performance.now();
  for (const [id, delta] of deltas) {
    if (now - delta.at >= DELTA_MS) deltas.delete(id);
  }
  document.querySelectorAll('.delta').forEach((node) => {
    if (!deltas.has(node.dataset.player)) node.remove();
  });
}

/** Compara el dinero de cada jugador con el estado anterior. Llamar con cada estado recibido. */
export function trackMoney(state) {
  const now = performance.now();
  for (const player of state.players) {
    const before = lastMoney.get(player.id);
    if (before !== undefined && before !== player.money) {
      deltas.set(player.id, { amount: player.money - before, at: now });
      setTimeout(pruneDeltas, DELTA_MS + 100);
    }
    lastMoney.set(player.id, player.money);
  }
}

/** Al reconectar se descarta el historial para no mostrar cambios ocurridos mientras se estaba fuera. */
export function resetMoneyTracking() {
  lastMoney.clear();
  deltas.clear();
}

function moneyDelta(playerId) {
  const delta = deltas.get(playerId);
  if (!delta) return null;
  const elapsed = Math.round(performance.now() - delta.at);
  const gain = delta.amount > 0;
  return el(
    'span',
    {
      class: `delta ${gain ? 'gain' : 'loss'}`,
      'data-player': playerId,
      // Como la lista se redibuja con cada estado, la animación continúa donde iba.
      style: { 'animation-delay': `-${elapsed}ms` },
    },
    `${gain ? '+' : '-'}$${Math.abs(delta.amount)}`,
  );
}

// ------------------------------------------------------------------- partida

let lastPendingKey = '';

/** Fuerza a reconstruir el panel de acción pendiente (p. ej. tras un error). */
export function resetPending() {
  lastPendingKey = '';
}

export function renderGame(state, meId, squares, handlers, { roomCode }) {
  const current = state.players.find((p) => p.id === state.current_player_id);
  const myTurn = Boolean(current) && current.id === meId;

  renderBanner(current, myTurn);
  renderActions(state, current, myTurn, handlers);
  renderPending(state, current, myTurn, squares, handlers);
  renderPlayers(state, meId, squares);
  renderLog(state);

  const endBtn = $('end-game-btn');
  endBtn.hidden = meId !== state.host_id;
  endBtn.onclick = handlers.endGame;
  setText('game-room-code', roomCode);
}

function renderBanner(current, myTurn) {
  const banner = $('turn-banner');
  banner.classList.toggle('my-turn', myTurn);
  banner.textContent = myTurn ? '¡Es tu turno!' : `Turno de ${current?.name ?? '…'}`;
}

function renderActions(state, current, myTurn, handlers) {
  const container = $('actions');
  if (!myTurn) {
    container.replaceChildren(el('p', { class: 'muted' }, `Esperando a ${current?.name ?? '…'}…`));
    return;
  }

  const allowed = new Set(state.allowed_actions);
  const buttons = [];
  if (allowed.has('roll')) {
    const label = state.extra_roll ? '🎲 Tirar de nuevo' : '🎲 Tirar dados';
    buttons.push(el('button', { class: 'btn primary', type: 'button', onclick: handlers.roll }, label));
  }
  if (allowed.has('pay_jail')) {
    buttons.push(el('button', { class: 'btn', type: 'button', onclick: handlers.payJail }, 'Pagar fianza'));
  }
  if (allowed.has('end_turn')) {
    buttons.push(el('button', { class: 'btn secondary', type: 'button', onclick: handlers.endTurn }, 'Terminar turno'));
  }

  const hints = [];
  if (state.extra_roll) {
    hints.push(
      el('p', { class: 'double-hint' }, '¡Sacaste dobles! Tira otra vez antes de terminar el turno.'),
    );
  }
  if (buttons.length === 0) {
    hints.push(el('p', { class: 'muted' }, 'Resuelve la acción pendiente para continuar.'));
  }
  if (current.in_jail && allowed.has('roll')) {
    hints.push(el('p', { class: 'muted' }, 'Estás en la cárcel: saca dobles o paga la fianza.'));
  }
  container.replaceChildren(el('div', { class: 'actions' }, buttons), ...hints);
}

function renderPending(state, current, myTurn, squares, handlers) {
  const panel = $('pending-panel');
  const pending = state.pending;
  const key = pending
    ? `${pending.type}:${pending.square}:${pending.question?.id ?? ''}:${myTurn}:${state.extra_roll}`
    : '';
  if (key === lastPendingKey) return;
  lastPendingKey = key;

  panel.replaceChildren();
  panel.hidden = !pending;
  if (!pending) return;

  if (pending.type === 'buy') {
    const square = squares[pending.square];
    panel.append(
      el(
        'div',
        { class: 'prop-card' },
        square.color && el('div', { class: `prop-band c-${square.color}` }),
        el('h3', {}, `${SQUARE_ICONS[square.type] ?? ''} ${square.name}`.trim()),
        el(
          'p',
          {},
          `Precio: $${square.price} · ` +
            (square.rent > 0 ? `Alquiler base: $${square.rent}` : 'Alquiler según los dados'),
        ),
      ),
    );
    if (myTurn) {
      panel.append(
        el(
          'div',
          { class: 'actions' },
          el('button', { class: 'btn primary', type: 'button', onclick: handlers.buy }, `Comprar ($${square.price})`),
          el('button', { class: 'btn', type: 'button', onclick: handlers.decline }, 'No comprar'),
        ),
      );
    } else {
      panel.append(el('p', { class: 'muted' }, `${current.name} está decidiendo si compra…`));
    }
    return;
  }

  // Pregunta de retrospectiva
  const { question } = pending;
  panel.append(
    el('h3', {}, '💬 Momento Retro'),
    el('p', { class: 'muted' }, question.category),
    el('p', { class: 'question' }, question.text),
  );
  if (!myTurn) {
    panel.append(el('p', { class: 'muted' }, `${current.name} está respondiendo…`));
    return;
  }
  const textarea = el('textarea', {
    maxlength: 500,
    rows: 3,
    placeholder: 'Escribe tu respuesta…',
    'aria-label': 'Tu respuesta',
  });
  panel.append(
    el(
      'form',
      {
        onsubmit: (event) => {
          event.preventDefault();
          handlers.answerRetro(textarea.value);
        },
      },
      textarea,
      el(
        'div',
        { class: 'actions' },
        el('button', { class: 'btn primary', type: 'submit' }, 'Enviar respuesta'),
        el('button', { class: 'btn', type: 'button', onclick: () => handlers.answerRetro('') }, 'Pasar'),
      ),
    ),
  );
  textarea.focus();
}

function propertyChip(square) {
  return el(
    'span',
    {
      class: `chip ${square.color ? `c-${square.color}` : 'c-none'}`,
      title: square.name,
    },
    SQUARE_ICONS[square.type] ?? '',
  );
}

function renderPlayers(state, meId, squares) {
  $('players-panel').replaceChildren(
    ...state.players.map((player) =>
      el(
        'div',
        {
          class: [
            'player-card',
            player.id === state.current_player_id && 'current',
            player.bankrupt && 'bankrupt',
            !player.connected && 'offline',
          ]
            .filter(Boolean)
            .join(' '),
        },
        el(
          'div',
          { class: 'player-head' },
          el('span', { class: 'dot', style: { '--color': player.color } }),
          el('strong', { class: 'player-name' }, player.name),
          el('span', { class: 'money-box' }, moneyDelta(player.id), el('span', { class: 'money' }, `$${player.money}`)),
        ),
        el('div', { class: 'badges' }, playerBadges(player, meId)),
        el('div', { class: 'chips' }, player.properties.map((i) => propertyChip(squares[i]))),
      ),
    ),
  );
}

function renderLog(state) {
  const log = $('log');
  log.replaceChildren(...state.log.map((line) => el('li', {}, line)));
  log.scrollTop = log.scrollHeight;
}

// ----------------------------------------------------------------- final

export function renderEnd(state, { roomCode }) {
  const winner = state.players.find((p) => p.id === state.winner_id);
  setText('winner-text', winner ? `🏆 ¡${winner.name} gana la partida!` : 'Partida terminada');

  const ranking = [...state.players].sort(
    (a, b) => Number(a.bankrupt) - Number(b.bankrupt) || b.net_worth - a.net_worth,
  );
  $('ranking').replaceChildren(
    ...ranking.map((player) =>
      el(
        'li',
        {},
        el('span', { class: 'dot', style: { '--color': player.color } }),
        el('strong', {}, player.name),
        player.bankrupt
          ? el('span', { class: 'muted' }, 'Quiebra')
          : el(
              'span',
              { class: 'muted' },
              `Patrimonio $${player.net_worth} (dinero $${player.money}, ${player.properties.length} propiedades)`,
            ),
      ),
    ),
  );

  const summary = state.retro_summary;
  const hasAnswers = Boolean(summary) && summary.total > 0;
  $('retro-summary').replaceChildren(
    ...(hasAnswers
      ? summary.by_category.map(renderCategory)
      : [el('p', { class: 'muted' }, 'Nadie respondió preguntas de retro.')]),
  );

  const downloadBtn = $('download-btn');
  downloadBtn.hidden = !hasAnswers;
  downloadBtn.onclick = () => downloadSummary(summary, roomCode);
}

function renderCategory({ category, items }) {
  return el(
    'section',
    { class: 'summary-category' },
    el('h3', {}, category),
    items.map((item) =>
      el(
        'div',
        { class: 'summary-question' },
        el('h4', {}, item.question),
        el(
          'ul',
          {},
          item.answers.map((a) => el('li', {}, el('strong', {}, `${a.player}: `), a.answer)),
        ),
      ),
    ),
  );
}

function summaryToMarkdown(summary) {
  const lines = ['# Resumen de la retrospectiva', ''];
  for (const { category, items } of summary.by_category) {
    lines.push(`## ${category}`, '');
    for (const item of items) {
      lines.push(`### ${item.question}`, '');
      for (const a of item.answers) {
        lines.push(`- **${a.player}:** ${a.answer.replace(/\s*\n\s*/g, ' ')}`);
      }
      lines.push('');
    }
  }
  return lines.join('\n');
}

function downloadSummary(summary, roomCode) {
  const blob = new Blob([summaryToMarkdown(summary)], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = el('a', { href: url, download: `retro-${roomCode}.md` });
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
