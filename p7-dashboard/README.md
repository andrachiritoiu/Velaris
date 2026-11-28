# OrbitalShield React console

Start the [OrbitalShield backend](../api/CONTRACTS.md#development-and-deployment) on `127.0.0.1:8000`. From `p7-dashboard`, install the pinned dependencies and start Vite.

```bash
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`, choose gateway quarantine, satellite loss, or QKD unavailable, and select **Run lab demo**. Vite forwards `/api` requests to the backend. The console initially shows a fictional topology preview. When the run completes, it displays the topology, incident, receiver checks, recovery plan and report returned by `POST /api/lab/demo`.

## Interaction model

- Drag to orbit the scene and scroll to zoom. Select a device to see its recorded status and the latest events.
- **Focus incident** selects a device affected by the reported incident. **Replay delivery** plays back a recorded recovery path with an accepted receiver verdict and an observed restoration time.
- `S` runs the demo and `Esc` selects the source device. Replay respects the operating system's reduced motion setting.

## Implementation notes

The Canvas 2D renderer drives both the map and the device hologram. `src/data/topology.js` supplies the initial preview. After a run, the map uses the backend topology and highlights the route supported by the receiver verdict and restoration record.

For a production build and local preview, keep the backend running and use `npm run build` and `npm run preview`. A static deployment needs the same `/api` route proxied to the backend.
