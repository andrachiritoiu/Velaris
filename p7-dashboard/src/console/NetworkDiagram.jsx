import { useMemo } from 'react'
import { clientName } from './mission'
import { segmentKey } from '../lib/topologyLayout'

// Flat, sky-to-ground view of the topology: satellites, gateways, terminals, clients.
// Layout is deterministic from the topology, so a custom network draws the same way.

const W = 1000
const ROWS = [
  { kind: 'satellite', label: 'Satellites', y: 64 },
  { kind: 'gateway', label: 'Ground gateways', y: 196 },
  { kind: 'terminal', label: 'Terminals', y: 328 },
  { kind: 'client', label: 'Clients', y: 456 },
]
const H = 520
const LEFT = 170
const RIGHT = 40

// Order each row by the average position of what it connects to below, to keep lines from crossing.
function layout(topology) {
  const clients = [...topology.clients].sort((a, b) => b.priority - a.priority || a.id.localeCompare(b.id))
  const clientIndex = new Map(clients.map((c, i) => [c.id, i]))
  const mean = (values) => values.length ? values.reduce((a, b) => a + b, 0) / values.length : Infinity
  const order = (items, key) => items.map((item) => ({ item, score: key(item) }))
    .sort((a, b) => a.score - b.score || a.item.id.localeCompare(b.item.id)).map(({ item }) => item)
  const routes = topology.routes
  const terminals = order(topology.terminals, (t) => mean(routes.filter((r) => r.terminal_id === t.id).map((r) => clientIndex.get(r.client_id))))
  const termIndex = new Map(terminals.map((t, i) => [t.id, i / Math.max(1, terminals.length - 1)]))
  const gateways = order(topology.gateways, (g) => mean(routes.filter((r) => r.gateway_id === g.id).map((r) => termIndex.get(r.terminal_id))))
  const gwIndex = new Map(gateways.map((g, i) => [g.id, i / Math.max(1, gateways.length - 1)]))
  const satellites = order(topology.satellites, (s) => mean(routes.filter((r) => r.satellite_id === s.id).map((r) => gwIndex.get(r.gateway_id))))

  const place = (items, row) => items.map((item, i) => {
    const span = W - LEFT - RIGHT
    const x = items.length === 1 ? LEFT + span / 2 : LEFT + 40 + (i * (span - 80)) / (items.length - 1)
    return { id: `${row.kind}:${item.id}`, kind: row.kind, ref: item.id, item, x, y: row.y }
  })
  const nodes = [
    ...place(satellites, ROWS[0]), ...place(gateways, ROWS[1]), ...place(terminals, ROWS[2]), ...place(clients, ROWS[3]),
  ]
  return { nodes, byId: new Map(nodes.map((n) => [n.id, n])) }
}

const routeNodes = (r) => [`satellite:${r.satellite_id}`, `gateway:${r.gateway_id}`, `terminal:${r.terminal_id}`, `client:${r.client_id}`]

// When several routes share a segment, the segment shows the most important of their states.
const RANK = ['idle', 'down', 'planned', 'keyed-pqc', 'keyed-qkd_emulated', 'validated', 'readable']
const rank = (state) => Math.max(0, RANK.indexOf(state))

export function edges(topology, states, brokenId) {
  const map = new Map()
  for (const route of topology.routes) {
    const path = routeNodes(route)
    for (let i = 0; i < 3; i += 1) {
      const key = segmentKey(path[i], path[i + 1])
      const touchesBroken = path[i] === brokenId || path[i + 1] === brokenId
      const state = touchesBroken ? 'down' : states.get(route.id) || 'idle'
      const current = map.get(key)
      if (!current) map.set(key, { key, from: path[i], to: path[i + 1], state, routes: [route.id], touchesBroken })
      else {
        current.routes.push(route.id)
        if (!current.touchesBroken && rank(state) > rank(current.state)) current.state = state
      }
    }
  }
  return [...map.values()]
}

export const STROKE = {
  idle: { stroke: '#3730AA', width: 1.5 },
  down: { stroke: '#3730AA', width: 1.5, dash: '3 5', opacity: 0.45 },
  readable: { stroke: '#FF653F', width: 3 },
  'keyed-qkd_emulated': { stroke: '#FFC85C', width: 2.5 },
  'keyed-pqc': { stroke: '#FFC85C', width: 2.5, dash: '7 4' },
  planned: { stroke: '#FFC85C', width: 2, dash: '2 5', opacity: 0.8 },
  validated: { stroke: '#FFC85C', width: 3.5 },
}

function curve(a, b) {
  const mid = (a.y + b.y) / 2
  return `M${a.x},${a.y} C${a.x},${mid} ${b.x},${mid} ${b.x},${b.y}`
}

function nodeLabel(node) {
  if (node.kind === 'client') return clientName(node.ref)
  if (node.kind === 'gateway') return node.item.name?.replace(/ gateway$/i, '') || node.ref
  return node.ref
}

function Glyph({ node, tone }) {
  const { x, y } = node
  const stroke = tone.stroke
  const fill = tone.fill
  if (node.kind === 'satellite') {
    return (
      <g>
        <rect x={x - 30} y={y - 6} width={16} height={12} rx={2} fill={fill} stroke={stroke} strokeWidth={1.5} />
        <rect x={x + 14} y={y - 6} width={16} height={12} rx={2} fill={fill} stroke={stroke} strokeWidth={1.5} />
        <line x1={x - 14} y1={y} x2={x + 14} y2={y} stroke={stroke} strokeWidth={1.5} />
        <circle cx={x} cy={y} r={10} fill={fill} stroke={stroke} strokeWidth={2} />
      </g>
    )
  }
  if (node.kind === 'gateway') {
    return (
      <g>
        <path d={`M${x - 15},${y - 4} A15,15 0 0 0 ${x + 15},${y - 4} Z`} fill={fill} stroke={stroke} strokeWidth={2} strokeLinejoin="round" />
        <line x1={x} y1={y + 11} x2={x} y2={y + 18} stroke={stroke} strokeWidth={2} />
        <line x1={x - 9} y1={y + 18} x2={x + 9} y2={y + 18} stroke={stroke} strokeWidth={2} strokeLinecap="round" />
        <line x1={x} y1={y - 4} x2={x + 8} y2={y - 14} stroke={stroke} strokeWidth={1.5} strokeLinecap="round" />
      </g>
    )
  }
  if (node.kind === 'terminal') {
    return <rect x={x - 9} y={y - 9} width={18} height={18} rx={4} fill={fill} stroke={stroke} strokeWidth={2} />
  }
  return null
}

export function NetworkDiagram({ topology, states, broken, lostClients, unservedClients, highlight, selectedId, selectedEdge, targets, onSelect, onSelectEdge, onHover }) {
  const { nodes, byId } = useMemo(() => layout(topology), [topology])
  const brokenId = broken ? `${broken.kind}:${broken.id}` : null
  const list = useMemo(() => edges(topology, states, brokenId), [topology, states, brokenId])
  const lit = highlight?.size ? highlight : null

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full" role="group" aria-label="Network diagram, satellites at the top down to clients at the bottom">
      {ROWS.map((row) => (
        <text key={row.kind} x={24} y={row.y + 5} className="fill-space-dim text-[15px]">{row.label}</text>
      ))}

      <g fill="none" strokeLinecap="round">
        {list.map((edge) => {
          const a = byId.get(edge.from)
          const b = byId.get(edge.to)
          if (!a || !b) return null
          const style = STROKE[edge.state] || STROKE.idle
          const dimmed = lit && !edge.routes.some((id) => lit.has(id))
          const selected = selectedEdge === edge.key
          return (
            <g key={edge.key}>
              {selected && <path d={curve(a, b)} stroke="#FFC85C" strokeWidth={style.width + 6} fill="none" opacity={0.22} strokeLinecap="round" />}
              <path d={curve(a, b)} stroke={style.stroke} strokeWidth={selected ? style.width + 1.5 : lit && !dimmed ? style.width + 1.5 : style.width}
                strokeDasharray={style.dash} opacity={dimmed ? 0.18 : style.opacity ?? 1}
                className="transition-[stroke,opacity,stroke-width] duration-300" />
              {onSelectEdge && (
                <path d={curve(a, b)} stroke="transparent" strokeWidth={16} fill="none" strokeLinecap="round"
                  className="cursor-pointer outline-none focus-visible:stroke-space-sky/40"
                  role="button" tabIndex={0} aria-pressed={selected}
                  aria-label={`Connection ${edge.from} to ${edge.to}, ${edge.routes.length} route${edge.routes.length === 1 ? '' : 's'}`}
                  onClick={() => onSelectEdge(edge)}
                  onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelectEdge(edge) } }} />
              )}
            </g>
          )
        })}
      </g>

      {nodes.map((node) => {
        const isBroken = node.id === brokenId
        const lost = node.kind === 'client' && lostClients?.has(node.ref)
        const unserved = node.kind === 'client' && unservedClients?.has(node.ref)
        const isTarget = targets && (node.kind === 'satellite' || node.kind === 'gateway') && !broken
        const selected = node.id === selectedId
        const onRoute = lit && topology.routes.some((r) => lit.has(r.id) && routeNodes(r).includes(node.id))
        const faded = lit && !onRoute
        const tone = isBroken
          ? { stroke: '#FF653F', fill: '#16115E' }
          : lost || unserved ? { stroke: '#FF653F', fill: '#1C1668' }
            : selected ? { stroke: '#FFC85C', fill: '#3730AA' }
              : { stroke: '#C9C3FF', fill: '#1C1668' }
        const label = nodeLabel(node)
        const interactive = Boolean(onSelect)
        return (
          <g key={node.id} opacity={faded ? 0.3 : isBroken ? 0.75 : 1}
            className={`transition-opacity duration-300 ${interactive ? 'cursor-pointer outline-none' : ''} ${isTarget ? 'diagram-target' : ''}`}
            role={interactive ? 'button' : undefined} tabIndex={interactive ? 0 : undefined}
            aria-label={`${label}${isBroken ? ', down' : ''}${lost ? ', lost service' : ''}${unserved ? ', not restored' : ''}`}
            aria-pressed={interactive ? selected : undefined}
            onClick={() => onSelect?.(node)}
            onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect?.(node) } }}
            onMouseEnter={() => onHover?.(node)} onMouseLeave={() => onHover?.(null)}
            onFocus={() => onHover?.(node)} onBlur={() => onHover?.(null)}>
            {/* generous invisible hit area */}
            <rect x={node.x - 44} y={node.y - 28} width={88} height={64} fill="transparent" />
            {(isTarget || selected) && (
              <circle cx={node.x} cy={node.y} r={26} fill="none" stroke={selected ? '#FFC85C' : '#FF653F'}
                strokeWidth={selected ? 2 : 1.5} strokeDasharray={selected ? undefined : '3 4'} className={isTarget && !selected ? 'diagram-target__ring' : ''} />
            )}
            {node.kind === 'client' ? (
              <g>
                <rect x={node.x - 74} y={node.y - 17} width={148} height={34} rx={17}
                  fill={tone.fill} stroke={tone.stroke} strokeWidth={selected ? 2.5 : 1.5} />
                <text x={node.x} y={node.y + 5} textAnchor="middle" className="fill-space-text text-[13px]">
                  {label.length > 24 ? `${label.slice(0, 22)}…` : label}
                </text>
                {unserved && (
                  <g transform={`translate(${node.x + 64} ${node.y - 26})`} aria-hidden="true">
                    <circle r={11} fill="#FF653F" />
                    <rect x={-4.5} y={-2} width={9} height={7} rx={1.5} fill="#16115E" />
                    <path d="M-2.5,-2 v-2.5 a2.5,2.5 0 0 1 5,0 v2.5" fill="none" stroke="#16115E" strokeWidth={1.6} />
                  </g>
                )}
              </g>
            ) : (
              <>
                <Glyph node={node} tone={tone} />
                {isBroken && (
                  <path d={`M${node.x - 9},${node.y - 9} L${node.x + 9},${node.y + 9} M${node.x + 9},${node.y - 9} L${node.x - 9},${node.y + 9}`}
                    stroke="#FF653F" strokeWidth={2.5} strokeLinecap="round" />
                )}
                <text x={node.x} y={node.y + (node.kind === 'gateway' ? 38 : 32)} textAnchor="middle"
                  className={`${isBroken ? 'fill-space-coral' : 'fill-space-muted'} text-[13px]`}>{label}</text>
              </>
            )}
          </g>
        )
      })}
    </svg>
  )
}

// Resolve a `kind:ID` node id (shared by the graph and the globe) back to its topology entry.
export function topologyNode(topology, id) {
  const [kind, ref] = [id.slice(0, id.indexOf(':')), id.slice(id.indexOf(':') + 1)]
  const list = { satellite: topology.satellites, gateway: topology.gateways, terminal: topology.terminals, client: topology.clients }[kind]
  const item = list?.find((entry) => entry.id === ref)
  return item ? { id, kind, ref, item } : null
}

export function DiagramLegend({ states }) {
  const present = new Set(states.values())
  const items = [
    ['readable', 'Readable by anyone listening'],
    ['keyed-qkd_emulated', 'Encrypted, quantum keys'],
    ['keyed-pqc', 'Encrypted, post-quantum keys'],
    ['planned', 'Planned recovery route'],
    ['validated', 'Delivery confirmed'],
    ['down', 'Down'],
  ].filter(([state]) => present.has(state))
  if (!items.length) items.push(['idle', 'Link, not tested yet'])
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-2 text-[12px] text-space-muted">
      {items.map(([state, text]) => {
        const s = STROKE[state]
        return (
          <li key={state} className="inline-flex items-center gap-2">
            <svg width="22" height="6" aria-hidden="true"><line x1="1" y1="3" x2="21" y2="3" stroke={s.stroke} strokeWidth={s.width} strokeDasharray={s.dash} opacity={s.opacity ?? 1} strokeLinecap="round" /></svg>
            {text}
          </li>
        )
      })}
    </ul>
  )
}
