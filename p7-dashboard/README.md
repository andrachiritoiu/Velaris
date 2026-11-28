# OrbitalShield React console

Start the [OrbitalShield backend](../api/CONTRACTS.md#development-and-deployment) on `127.0.0.1:8000`. From `p7-dashboard`, install the pinned dependencies and start Vite.

```bash
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. In **Full demo**, choose gateway quarantine, satellite loss, or QKD unavailable and select **Run lab demo**. It displays the simulated topology, incident, recorded receiver checks and recovery report from `POST /api/lab/demo`.

In **Step by step**, select **Import example** or **Build topology**, then advance one stage at a time. Select a gateway or satellite on the map when injecting the incident. This mode resumes the last manual run from this browser while the backend still holds it. **Key status** queries the active manual run. Use **Generate SOC brief** after scanning to review the mitigation and recovery actions for that run.

Vite forwards `/api` and `/health` to the backend. Set `VITE_API_TARGET` before starting Vite to use a different backend address.

## Interaction model

- Drag to orbit the scene and scroll to zoom. Select a device to see its recorded status and the latest events.
- **Focus incident** selects a device affected by the reported incident. **Replay delivery** plays back a recorded recovery path with an accepted receiver verdict and an observed restoration time.
- `S` runs the demo and `Esc` selects the source device. Replay respects the operating system's reduced motion setting.
- The **Quantum key distribution** panel displays emulated reference-link telemetry from P5, including per-link QBER, key-pool usage, and the audit feed. Open **Key status** in Step by step to inspect a custom run's providers.

## Implementation notes

The Three.js globe highlights delivery paths backed by receiver evidence. `geoSites.js` places synthetic ground nodes at illustrative European locations and satellites in schematic orbital positions. The globe loads a local Earth texture when available, tries the CDN next, and has a dark globe fallback. If WebGL is unavailable, use the device list. The device hologram uses Canvas 2D.

The QKD panel uses the `/api/keys/qkd` reference endpoints and renders its chart with Recharts. [P5 detail fields](../docs/qkd-emulator.md) · [Frontend handoff](../docs/p6-backend-integration.md#frontend-handoff)

For a production build and local preview, keep the backend running and use `npm run build` and `npm run preview`. A static deployment needs `/api` and `/health` routed to the backend.
