const canvas = document.getElementById('spaceCanvas');
const ctx = canvas.getContext('2d');
const stage = document.querySelector('.space-stage');

const nodes = [
  { id: 'orbit-01', name: 'ORBIT-01', role: 'Primary satellite / GEO relay', kind: 'SOURCE', address: 'ORB://01.04.19', color: '#74f3ff', x: -1.35, y: -.45, z: .25 },
  { id: 'orbit-02', name: 'ORBIT-02', role: 'Standby satellite / backup', kind: 'SOURCE', address: 'ORB://02.08.11', color: '#76a8ff', x: -1.15, y: .65, z: -.3 },
  { id: 'north', name: 'NORTH-G1', role: 'Teleport / 40 Mbps', kind: 'RELAY', address: 'GND://N.17.42', color: '#76a8ff', x: -.35, y: -.75, z: .1 },
  { id: 'east', name: 'EAST-G2', role: 'Teleport / 35 Mbps', kind: 'RELAY', address: 'GND://E.09.77', color: '#76a8ff', x: -.18, y: .05, z: .55 },
  { id: 'west', name: 'WEST-G3', role: 'Teleport / quarantinable', kind: 'RELAY', address: 'GND://W.22.03', color: '#76a8ff', x: -.25, y: .83, z: -.45 },
  { id: 'military', name: 'MIL-CMD', role: 'Priority 5 / 20 Mbps', kind: 'TARGET', address: 'SVC://MIL.001', color: '#ffbd62', x: 1.08, y: -.8, z: -.05 },
  { id: 'government', name: 'GOV-NET', role: 'Priority 4 / 25 Mbps', kind: 'TARGET', address: 'SVC://GOV.014', color: '#ffbd62', x: 1.3, y: -.18, z: .35 },
  { id: 'emergency', name: 'CIV-EMS', role: 'Priority 5 / 30 Mbps', kind: 'TARGET', address: 'SVC://EMS.003', color: '#ffbd62', x: 1.12, y: .47, z: -.2 },
  { id: 'critical', name: 'GRID-OPS', role: 'Priority 3 / 20 Mbps', kind: 'TARGET', address: 'SVC://GRID.044', color: '#ffbd62', x: 1.38, y: .9, z: .15 },
];

const links = [
  ['orbit-01', 'north'], ['orbit-01', 'east'], ['orbit-01', 'west'], ['orbit-02', 'east'], ['orbit-02', 'west'],
  ['north', 'military'], ['north', 'government'], ['east', 'government'], ['east', 'emergency'], ['west', 'critical'], ['west', 'emergency'],
];
const path = ['orbit-01', 'east', 'emergency'];
const state = { yaw: -.35, pitch: -.12, zoom: 1, selected: 'orbit-01', pointer: null, packet: null, failure: false, rekey: false, phase: 'plain', lastTimestamp: performance.now(), stars: [] };

const $ = (id) => document.getElementById(id);
const palette = { cyan: '#74f3ff', blue: '#76a8ff', amber: '#ffbd62', red: '#ff5f71', green: '#8dffbe', dim: '#70818e', faint: '#31404b' };

for (let i = 0; i < 120; i++) state.stars.push({ x: Math.random() * 2 - 1, y: Math.random() * 2 - 1, z: Math.random(), size: Math.random() * 1.3 + .2, a: Math.random() * .5 + .12 });

function resize() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.floor(rect.width * dpr);
  canvas.height = Math.floor(rect.height * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

function rotate(point) {
  const cy = Math.cos(state.yaw), sy = Math.sin(state.yaw), cp = Math.cos(state.pitch), sp = Math.sin(state.pitch);
  const x = point.x * cy - point.z * sy;
  const z = point.x * sy + point.z * cy;
  return { x, y: point.y * cp - z * sp, z: point.y * sp + z * cp };
}

function project(point) {
  const rect = canvas.getBoundingClientRect();
  const r = rotate(point);
  const depth = Math.max(.22, r.z + 2.5);
  const scale = (Math.min(rect.width, rect.height) * .34 * state.zoom) / depth;
  return { x: rect.width * .4 + r.x * scale, y: rect.height * .52 + r.y * scale, z: r.z, scale };
}

function nowLabel() { return new Date().toLocaleTimeString('en-GB', { hour12: false }); }

function drawStars(time) {
  const rect = canvas.getBoundingClientRect();
  ctx.clearRect(0, 0, rect.width, rect.height);
  ctx.fillStyle = '#04070c';
  ctx.fillRect(0, 0, rect.width, rect.height);

  state.stars.forEach((star) => {
    const twinkle = .62 + Math.sin(time * .0013 + star.z * 18) * .2;
    const x = rect.width * (.1 + star.x * .45) + (state.yaw * star.z * 11);
    const y = rect.height * (.08 + star.y * .84) + (state.pitch * star.z * 6);
    ctx.fillStyle = `rgba(173, 219, 236, ${star.a * twinkle})`;
    ctx.fillRect(x, y, star.size, star.size);
  });

  const projected = new Map(nodes.map((node) => [node.id, project(node)]));
  ctx.lineWidth = 1;
  links.forEach(([a, b]) => {
    const pa = projected.get(a), pb = projected.get(b);
    const compromised = state.failure && (a === 'west' || b === 'west');
    const trustedPath = path.includes(a) && path.includes(b) && path.indexOf(b) === path.indexOf(a) + 1;
    ctx.strokeStyle = compromised ? 'rgba(255, 95, 113, .55)' : trustedPath ? 'rgba(116, 243, 255, .85)' : 'rgba(49, 64, 75, .78)';
    ctx.setLineDash(compromised ? [5, 6] : trustedPath ? [] : [2, 7]);
    ctx.beginPath(); ctx.moveTo(pa.x, pa.y); ctx.lineTo(pb.x, pb.y); ctx.stroke();
  });
  ctx.setLineDash([]);

  [...nodes].sort((a, b) => projected.get(a.id).z - projected.get(b.id).z).forEach((node) => drawNode(node, projected.get(node.id), time));
  if (state.packet) drawPacket(projected, time);
}

function drawNode(node, p, time) {
  const selected = state.selected === node.id;
  const scale = Math.max(.62, Math.min(1.4, p.scale / 130));
  const radius = (node.kind === 'TARGET' ? 4 : 5) * scale;
  const isFailed = state.failure && node.id === 'west';
  ctx.globalAlpha = isFailed ? .45 : 1;
  ctx.fillStyle = isFailed ? palette.red : node.color;
  ctx.shadowColor = ctx.fillStyle;
  ctx.shadowBlur = selected ? 18 : 8;
  ctx.beginPath(); ctx.arc(p.x, p.y, radius, 0, Math.PI * 2); ctx.fill(); ctx.shadowBlur = 0;
  if (selected) { ctx.strokeStyle = node.color; ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(p.x, p.y, radius + 9 + Math.sin(time * .003) * 2, 0, Math.PI * 2); ctx.stroke(); }
  if (node.kind !== 'TARGET' || selected) {
    ctx.fillStyle = isFailed ? palette.red : node.color;
    ctx.font = '9px SFMono-Regular, Consolas, monospace';
    ctx.fillText(node.name, p.x + 11, p.y - 6);
    ctx.fillStyle = '#526773';
    ctx.font = '8px SFMono-Regular, Consolas, monospace';
    ctx.fillText(node.role.split(' / ')[0], p.x + 11, p.y + 7);
  }
  ctx.globalAlpha = 1;
}

function drawPacket(projected, time) {
  const packet = state.packet;
  const a = projected.get(path[packet.edge]);
  const b = projected.get(path[packet.edge + 1]);
  const t = Math.min(1, packet.progress);
  const x = a.x + (b.x - a.x) * t;
  const y = a.y + (b.y - a.y) * t;
  ctx.fillStyle = packet.phase === 'encrypt' ? palette.amber : palette.cyan;
  ctx.shadowColor = ctx.fillStyle; ctx.shadowBlur = 16;
  ctx.beginPath(); ctx.moveTo(x, y - 5); ctx.lineTo(x + 5, y); ctx.lineTo(x, y + 5); ctx.lineTo(x - 5, y); ctx.closePath(); ctx.fill(); ctx.shadowBlur = 0;
  ctx.strokeStyle = packet.phase === 'encrypt' ? 'rgba(255, 189, 98, .5)' : 'rgba(116, 243, 255, .4)';
  ctx.beginPath(); ctx.arc(x, y, 13 + Math.sin(time * .01) * 2, 0, Math.PI * 2); ctx.stroke();
}

function appendTranscript(tag, text, tone = 'neutral') {
  const line = document.createElement('p');
  line.innerHTML = `<span class="transcript-time">${nowLabel()}</span><span class="transcript-tag ${tone}">${tag}</span>${text}`;
  $('transcript').appendChild(line);
  $('transcript').scrollTop = $('transcript').scrollHeight;
}

function setPhase(phase) {
  state.phase = phase;
  document.querySelectorAll('.phase').forEach((el) => { const active = el.dataset.phase === phase; el.classList.toggle('active', active); el.classList.toggle('done', ['auth', 'encrypt', 'relay', 'ack'].indexOf(el.dataset.phase) < ['plain', 'auth', 'encrypt', 'relay', 'ack'].indexOf(phase)); });
  $('packetState').textContent = phase.toUpperCase();
  $('packetState').className = `packet-state ${phase === 'ack' ? 'running' : ''}`;
  $('railTitle').textContent = phase === 'plain' ? 'Preparing payload' : phase === 'ack' ? 'Payload delivered / ACK received' : `Payload in transit · ${phase.toUpperCase()}`;
  $('railCipher').textContent = phase === 'plain' ? 'AES—GCM · READY' : phase === 'encrypt' || phase === 'relay' || phase === 'ack' ? 'AES—GCM · SEALED' : 'AUTH TAG · CHECKING';
}

function sendPayload() {
  if (state.packet) return;
  state.packet = { edge: 0, progress: 0, phase: 'plain' };
  setPhase('plain'); appendTranscript('TX', 'payload HELLO / 24 B staged', 'neutral');
  const phases = ['auth', 'encrypt', 'relay', 'ack'];
  let phaseIndex = 0;
  const timer = window.setInterval(() => {
    if (!state.packet) { window.clearInterval(timer); return; }
    state.packet.progress += .045;
    if (state.packet.progress > 1) { state.packet.progress = 0; state.packet.edge += 1; }
    if (state.packet.edge === 1 && phaseIndex === 0) { phaseIndex = 1; state.packet.phase = 'auth'; setPhase('auth'); appendTranscript('AUTH', 'signature + freshness verified', 'cyan'); }
    if (state.packet.edge === 1 && phaseIndex === 1) { phaseIndex = 2; state.packet.phase = 'encrypt'; setPhase('encrypt'); appendTranscript('SEAL', 'AES—GCM / nonce 7A-19-C2', 'amber'); }
    if (state.packet.edge === 2 && phaseIndex === 2) { phaseIndex = 3; state.packet.phase = 'relay'; setPhase('relay'); appendTranscript('FWD', 'east gateway accepted route', 'cyan'); }
    if (state.packet.edge >= path.length - 1 && state.packet.progress > .8 && phaseIndex === 3) { phaseIndex = 4; state.packet.phase = 'ack'; setPhase('ack'); appendTranscript('ACK', 'CIV-EMS received / integrity match', 'cyan'); window.setTimeout(() => { state.packet = null; }, 500); }
  }, 36);
  toast('Payload launched: ORBIT-01 → EAST-G2 → CIV-EMS');
}

function injectFailure() {
  state.failure = !state.failure;
  const node = nodes.find((item) => item.id === 'west');
  if (state.failure) { appendTranscript('FAIL', `${node.name} quarantined / shared trust domain rejected`, 'red'); toast('Failure injected: WEST-G3 is now outside the trusted path.'); }
  else { appendTranscript('REST', `${node.name} returned / trust boundary restored`, 'cyan'); toast('Failure cleared: WEST-G3 is listening again.'); }
  updateSelected();
}

function rekey() { state.rekey = true; appendTranscript('KEY', 'session key rotated / old nonce invalidated', 'amber'); toast('Session rekeyed. Previous payload nonce is no longer valid.'); window.setTimeout(() => { state.rekey = false; }, 900); }

function updateSelected() {
  const node = nodes.find((item) => item.id === state.selected) || nodes[0];
  $('selectedKind').textContent = node.kind;
  $('selectedName').textContent = node.name;
  $('selectedRole').textContent = node.role;
  $('selectedAddress').textContent = node.address;
  $('selectedLink').textContent = state.failure && node.id === 'west' ? 'QUARANTINED' : 'LISTENING';
  $('selectedLink').className = state.failure && node.id === 'west' ? 'fail' : '';
  $('selectedTrust').textContent = state.failure && node.id === 'west' ? 'REJECTED' : state.rekey ? 'ROTATING' : 'VERIFIED';
  $('selectedTrust').className = state.failure && node.id === 'west' ? 'fail' : state.rekey ? 'warn' : 'ok';
  $('selectedEvent').textContent = `${nowLabel()} UTC`;
  $('selectedStar').style.color = node.color;
  $('selectionHint').classList.add('hidden');
}

function hitTest(x, y) {
  const rect = canvas.getBoundingClientRect();
  let hit = null; let best = 18;
  nodes.forEach((node) => { const p = project(node); const d = Math.hypot(p.x - x, p.y - y); if (d < best) { hit = node; best = d; } });
  return hit;
}

function toast(message) { const el = $('toast'); el.textContent = message; el.classList.add('visible'); clearTimeout(toast.timer); toast.timer = setTimeout(() => el.classList.remove('visible'), 2800); }

function loop(time) { drawStars(time); requestAnimationFrame(loop); }

canvas.addEventListener('pointerdown', (event) => { state.pointer = { x: event.clientX, y: event.clientY, yaw: state.yaw, pitch: state.pitch }; stage.classList.add('is-dragging'); canvas.setPointerCapture(event.pointerId); });
canvas.addEventListener('pointermove', (event) => { if (!state.pointer) return; const dx = event.clientX - state.pointer.x; const dy = event.clientY - state.pointer.y; state.yaw = state.pointer.yaw + dx * .004; state.pitch = Math.max(-.9, Math.min(.9, state.pointer.pitch + dy * .003)); });
canvas.addEventListener('pointerup', (event) => { const origin = state.pointer; state.pointer = null; stage.classList.remove('is-dragging'); canvas.releasePointerCapture(event.pointerId); if (origin && Math.abs(event.clientX - origin.x) < 5 && Math.abs(event.clientY - origin.y) < 5) { const rect = canvas.getBoundingClientRect(); const hit = hitTest(event.clientX - rect.left, event.clientY - rect.top); if (hit) { state.selected = hit.id; updateSelected(); } } });
canvas.addEventListener('wheel', (event) => { event.preventDefault(); state.zoom = Math.max(.72, Math.min(1.35, state.zoom - event.deltaY * .0007)); }, { passive: false });
window.addEventListener('resize', resize);
document.addEventListener('keydown', (event) => { if (event.key === 'Escape') { state.selected = 'orbit-01'; updateSelected(); } if (event.key.toLowerCase() === 's') sendPayload(); });
document.getElementById('sendBtn').addEventListener('click', sendPayload);
document.getElementById('failureBtn').addEventListener('click', injectFailure);
document.getElementById('rekeyBtn').addEventListener('click', rekey);
resize(); updateSelected(); requestAnimationFrame(loop);
