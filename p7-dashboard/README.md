# OrbitalShield · React space console

OrbitalShield is a focused React + Vite + Tailwind prototype for the P7 CASSINI workstream. It turns a secure message path into a small, explorable space system: devices become meaningful stars, links become trust boundaries, and a moving packet shows the message lifecycle.

## Install and run

```bash
npm install
npm run dev
```

For a production build:

```bash
npm run build
npm run preview
```

## Interaction model

- Drag the topology to rotate its 3D-style projection; scroll to zoom.
- Click a device to inspect its address, role, trust state and recent events.
- **Send test message** animates `ORBIT-01 → EAST-G2 → CIV-EMS` through message, identity, encryption, forwarding and delivery confirmation.
- **Simulate outage** isolates `WEST-G3` and makes the affected trust links visible.
- **Rotate session key** records a key event and briefly exposes the rotating trust state.
- `Esc` returns focus to the source node; `S` sends the test message.

## Implementation notes

The 3D feel is a dependency-free canvas projection rather than a decorative particle field or a heavyweight WebGL scene. Its nodes and links come from the topology data in `src/data/topology.js`; the packet moves along the same route the UI describes. The background uses a restrained, locally rendered star field and two low-opacity nebula fields to keep the scene atmospheric without competing with the network.

This is a static demo with deterministic local data. It does not control satellites, perform live RF detection, implement QKD, or provide an accredited security certification.
