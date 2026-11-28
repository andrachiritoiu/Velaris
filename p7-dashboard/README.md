# C3-ORBIT / P7 interactive space console

Standalone frontend prototype for the P7 workstream. Every device is rendered as a star in a procedural 3D-style projection. Lines show the trust topology; the payload is a moving diamond that visibly traverses the selected route and advances through plaintext, authentication, encryption, forwarding and acknowledgement.

No backend or external dependency is required.

## Run

Open `index.html` in a browser, or serve this folder with any static file server.

## Demo script

1. Drag the space to rotate the orbital view; use the wheel to zoom.
2. Click any star to inspect its role, address, trust state and local transcript.
3. Click **SEND PAYLOAD** and let the packet travel `ORBIT-01 → EAST-G2 → CIV-EMS`.
4. Click **INJECT FAILURE** to quarantine `WEST-G3` and expose the red compromised links.
5. Click **REKEY** to show session-key rotation and the trust state change.
6. Press `Esc` to return focus to the source node; press `S` as a keyboard shortcut for send.

The UI intentionally avoids dashboard cards, KPI tiles, gradients, decorative checkmarks and fake operational claims. It is a visualization prototype, not a live satellite-control system, QKD implementation or accredited security certification.
