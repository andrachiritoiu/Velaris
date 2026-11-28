# P7 master brief — C3-ORBIT space console

## Role

You are the P7 frontend owner for the CASSINI hackathon prototype. Work only on the isolated branch `codex/p7-dashboard`. Build a focused, demo-ready visualization of cyber-resilient message delivery across a space/ground network.

## Product concept

Turn the network into a navigable star field. Each satellite, ground station or service endpoint is a star. Thin lines are trust links. A message is a luminous packet that physically travels across the selected route. The interface must make the security story visible without a wall of explanatory UI:

`PLAINTEXT → AUTH TAG → ENCRYPT → FORWARD → ACK`

The moment a link fails, the topology should make the consequence obvious: the affected node is quarantined, its route becomes red/dashed, and the transcript records the event. Rekeying should show a key-rotation event and the updated trust state.

## Visual direction

- Original space-operations console, not a generic SaaS dashboard.
- Full-viewport composition with one primary canvas and a restrained inspector.
- Simulated 3D perspective is acceptable for the hackathon; the user should be able to rotate and zoom the topology.
- Solid near-black space background, crisp stars, thin lines, cyan/blue trusted paths, amber cryptographic state and red failure state.
- Typography should feel like a flight/network console: compact sans for labels and monospace for protocol data.
- Information density comes from the topology and event transcript, not from decorative panels.

## Explicit anti-patterns

Do not add card grids, KPI/statistic tiles, progress checklists, badges everywhere, gradients, generic hero sections, stock space imagery, emoji UI, or fake claims that the demo controls real satellites. Do not bury the message path under business copy.

## Required interactions

1. Drag the canvas to rotate the view.
2. Scroll to zoom.
3. Click a star to inspect device role, address, trust and link state.
4. `SEND PAYLOAD` animates a packet from source through a relay to a target and advances the five protocol phases.
5. `INJECT FAILURE` quarantines one relay and exposes the compromised links.
6. `REKEY` appends a session-key rotation event and briefly exposes a rotating trust state.
7. `Esc` returns selection to the source; `S` launches the payload.

## Acceptance criteria

- Works from a static folder with no network or build step.
- Canvas remains responsive and usable at desktop and narrow mobile widths.
- Buttons and keyboard shortcuts have visible, understandable effects.
- No runtime errors in the browser console.
- The demo can be explained in under 30 seconds: “devices are stars, links are trust boundaries, the packet is the message, and the rail shows what cryptographic step is happening.”
- The UI communicates a concrete P7 story: protect Galileo/Copernicus-adjacent critical services by making message integrity, route trust and failure containment observable.

## Scope boundary

This is a hackathon visualization and interaction prototype. Use deterministic local demo data. Do not claim live RF detection, satellite command authority, production-grade cryptography, QKD, certification or a validated operational metric unless the implementation actually provides it.
