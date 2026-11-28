# OrbitalShield · React space console

OrbitalShield is a focused React + Vite + Tailwind prototype for the P7 CASSINI workstream. It turns a secure message path into a small, explorable space system: devices become modelled 3D hardware, links become trust boundaries, and a moving packet shows the message lifecycle — all inside a mission-console UI.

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

- Drag the scene to orbit it in 3D; scroll to zoom. When left idle it drifts slowly on its own.
- Click a device to inspect it — the right rail shows a live, rotating model of that exact object plus its address, trust state and recent events.
- **Send message** animates `ORBIT-01 → EAST-G2 → CIV-EMS` through message, identity, encryption, forwarding and delivery confirmation.
- **Simulate outage** isolates `WEST-G3` and makes the affected trust links visible.
- **Rotate key** records a key event and briefly exposes the rotating trust state.
- `Esc` resets the camera; `S` sends the test message.

## Implementation notes

The scene is a dependency-free Canvas 2D renderer — no WebGL, no 3D library. `src/lib/models.js` is a small flat-shaded polygon engine: each device is built from real primitives (a satellite bus with solar wings and a dish, a ground station with a tilted parabolic dish and mast, a mission service as a crystalline vault), depth-sorted and lit by a single raked key light. The same engine drives both the main map (`SpaceMap.jsx`) and the inspector hologram (`DeviceHologram.jsx`).

Nodes, links and the payload route come from `src/data/topology.js`. The backdrop is a locally rendered three-layer parallax star field with violet/blue/ember nebula gradients and true 3D orbit rings, kept at low opacity so the hardware stays legible. Everything runs on a single `requestAnimationFrame` loop with a capped device-pixel-ratio and honours `prefers-reduced-motion`.

This is a static demo with deterministic local data. It does not control satellites, perform live RF detection, implement QKD, or provide an accredited security certification.
