---
version: 1
slug: "p7-dashboard-src-landing-landing-jsx"
primary_target: "p7-dashboard/src/landing/Landing.jsx"
related_targets: []
---

# Landing page (`/`)

Mode: Persuade. Audience: satellite and critical-infrastructure security/ops teams first, hackathon judges second. Action: open the live console (`/console`). Proof: sourced incidents (KA-SAT, Baltic jamming, Europol HNDL), lab benchmark 75 vs 30 Mbps. Constraints: emulated QKD labelled; no invented customers, prices or deployments; dashboard at `/console` keeps its own look.

## Direction contract

THESIS: A satellite link is shown surviving its own failure, scrubbed by the visitor's scroll. Refuses the category default of a starfield, a globe and three feature cards.

OWN-WORLD: Dusk. Ground #16115E everywhere; #3730AA as cool fill light, rules and quiet panels; #FF653F for the one action and incident state; #FFC85C for the link beam, key bits and live values; warm off-white text. Made Tommy at every size. A bare rock island lit by an orange sun from one side and indigo from the other; no green, no glass, no cards.

STORY: The visitor sees a secure link, watches it fail on scroll, sees it recovered onto a second satellite with policy-respecting keys, reads why quantum plus PQC, sees the benchmark, opens the console.

FIRST VIEWPORT: Full-bleed WebGL island centre-right at ~60% viewport height, satellite orbiting with a gold beam to the dish. Headline top-left, three lines, ~5.5rem. Subline under it, then the orange "Open the live console" button and a quiet "How it works" link. Thin nav across the top. Bottom-left a live link-status readout (route, cipher, key source, state) that changes with scroll; labelled lab simulation.

FORM: Alethia-style pinned 3D scroll narrative, user-supplied reference. seed: none (pinned) — "Implement a landing page inspired from https://ro.pinterest.com/pin/1107181889671199339/ using the color palette found in ui-docs. Use the blender mcp for modelling"; hero subject, scroll story and palette roles confirmed in grilling rounds 1–2.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

Signature interaction: scroll scrubs one choreographed timeline (steady beam → beam flicker and satellite goes dark → camera orbits, second satellite takes the link → beam becomes key-bit particles → island recedes), and the status readout changes state in lockstep. Motion grammar: Lenis smooth scroll, exponential ease-out, nothing hidden by default.
