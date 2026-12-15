const TYPE_ICONS = {
  go: '🏁',
  jail: '🔒',
  go_to_jail: '👮',
  chance: '❓',
  retro: '💬',
  tax: '💸',
  railroad: '🚂',
  utility: '💡',
};
const CORNERS = new Set([0, 10, 20, 30]);

let squareNodes = [];
let diceNodes = [];
let rollTextNode = null;

/** Posición en la cuadrícula de 11x11: la casilla 0 es la esquina inferior derecha. */
export function gridPosition(index) {
  if (index <= 10) return { row: 11, col: 11 - index };
  if (index <= 20) return { row: 11 - (index - 10), col: 1 };
  if (index <= 30) return { row: 1, col: 1 + (index - 20) };
  return { row: 1 + (index - 30), col: 11 };
}

function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function priceLabel(square) {
  if (square.type === 'tax') return `-$${square.amount}`;
  if (square.price > 0) return `$${square.price}`;
  return '';
}

function squareTitle(square) {
  const lines = [square.name];
  if (square.price > 0) lines.push(`Precio: $${square.price}`);
  if (square.type === 'property' || square.type === 'railroad') {
    lines.push(`Alquiler base: $${square.rent}`);
  }
  if (square.type === 'tax') lines.push(`Impuesto: $${square.amount}`);
  return lines.join('\n');
}

function buildSquare(square) {
  const node = make('div', `square type-${square.type}`);
  if (CORNERS.has(square.index)) node.classList.add('corner');
  const { row, col } = gridPosition(square.index);
  node.style.gridRow = String(row);
  node.style.gridColumn = String(col);
  node.title = squareTitle(square);

  if (square.color) node.append(make('div', `band c-${square.color}`));
  const icon = TYPE_ICONS[square.type];
  if (icon) node.append(make('div', 'sq-icon', icon));
  node.append(make('div', 'sq-name', square.name));
  node.append(make('div', 'sq-price', priceLabel(square)));
  node.append(make('div', 'tokens'));
  return node;
}

function buildCenter() {
  const center = make('div', 'board-center');
  center.append(make('div', 'board-logo', 'Retro Monopoly'));

  const dice = make('div', 'dice');
  diceNodes = [make('div', 'die', '–'), make('div', 'die', '–')];
  dice.append(...diceNodes);
  rollTextNode = make('div', 'roll-text');
  rollTextNode.setAttribute('aria-live', 'polite');

  center.append(dice, rollTextNode);
  return center;
}

export function buildBoard(container, squares) {
  squareNodes = squares.map(buildSquare);
  container.replaceChildren(...squareNodes, buildCenter());
}

function buildToken(player, isCurrent) {
  const token = make('span', 'token', [...player.name][0].toUpperCase());
  token.style.setProperty('--color', player.color);
  token.title = player.name;
  if (isCurrent) token.classList.add('current');
  if (player.in_jail) token.classList.add('in-jail');
  return token;
}

export function updateBoard(state) {
  const playersById = new Map(state.players.map((p) => [p.id, p]));

  squareNodes.forEach((node, index) => {
    const owner = playersById.get(state.owners[index]);
    node.classList.toggle('owned', Boolean(owner));
    if (owner) node.style.setProperty('--owner', owner.color);
    else node.style.removeProperty('--owner');
    node.querySelector('.tokens').replaceChildren();
  });

  for (const player of state.players) {
    if (player.bankrupt) continue;
    const isCurrent = player.id === state.current_player_id;
    squareNodes[player.position]
      ?.querySelector('.tokens')
      .append(buildToken(player, isCurrent));
  }

  const roll = state.last_roll;
  diceNodes[0].textContent = roll ? roll.d1 : '–';
  diceNodes[1].textContent = roll ? roll.d2 : '–';
  rollTextNode.textContent = roll
    ? `Total: ${roll.total}${roll.is_double ? ' · ¡Dobles!' : ''}`
    : '';
}
