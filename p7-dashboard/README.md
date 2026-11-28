# OrbitalShield React console

Start the [OrbitalShield backend](../api/CONTRACTS.md#development-and-deployment) on `127.0.0.1:8000`. From `p7-dashboard`, install the pinned dependencies and start Vite.

```bash
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. In **Full demo**, choose gateway quarantine, satellite loss, or QKD unavailable and select **Run lab demo**. It displays the simulated topology, incident, recorded receiver checks and recovery report from `POST /api/lab/demo`.

In **Step by step**, select **Import example**, then advance one stage at a time. Select a gateway or satellite on the map when injecting the incident. This mode resumes the last manual run from this browser while the backend still holds it. **Key status** queries the active manual run.

Vite forwards `/api` and `/health` to the backend. Set `VITE_API_TARGET` before starting Vite to use a different backend address.

## Interaction model

- Drag to orbit the scene and scroll to zoom. Select a device to see its recorded status and the latest events.
- **Focus incident** selects a device affected by the reported incident. **Replay delivery** plays back a recorded recovery path with an accepted receiver verdict and an observed restoration time.
- `S` runs the demo and `Esc` selects the source device. Replay respects the operating system's reduced motion setting.

## Implementation notes

The main map is a 3D Earth globe (`src/components/SpaceMap.jsx`, three.js r160): ground and client nodes sit on the surface, satellites float on a schematic orbit above the links they serve, and routes are drawn as arcs with the delivery path highlighted. The device hologram is still a Canvas 2D render. `src/data/topology.js` supplies the initial preview; after a run the globe uses the backend topology and highlights the route supported by the receiver verdict and restoration record.

Ground nodes are pinned to capital-city coordinates from `src/data/geoSites.js`. The backend topology carries no geographic coordinates, so these are **display-only demo positions — not the real location of the hardware** — and the satellites use schematic orbit positions, not real ephemeris. The globe caps `devicePixelRatio` at 2, batches markers in one `InstancedMesh`, reuses scratch vectors (no per-frame allocation), rebuilds positions only when the data changes, pauses rendering when the tab is hidden, disposes all GPU resources on unmount, and honours `prefers-reduced-motion`.

For a production build and local preview, keep the backend running and use `npm run build` and `npm run preview`. A static deployment needs `/api` and `/health` routed to the backend.
