# Console redesign plan: a guided mission

Status: PR 1 (restyle and structure) built on `feature/console-guided`, not yet committed. Decisions agreed with the user on 2026-11-28.

## Problem

The console at `/console` runs the lab, but a visitor cannot follow it:

- A step changes nothing on screen. After **Scan**, the globe and inspector stay the same, the button relabels to "Protect", and the findings land about 1,400px below the fold.
- No step says what it does or why it matters. Results use raw jargon (SPOF, false redundancy, QBER, ML-KEM) and IDs such as `R:GW-BUC:SAT-C:T-EMS-1`.
- Findings never highlight anything on the map.
- The whole-Earth globe shrinks 16 devices to a few dots. It opens facing the Americas, and the wheel zooms it instead of scrolling the page.
- Six panels are visible at every stage with no hierarchy (findings, security report, SOC brief, crypto benchmark, QKD, timeline).
- "Full demo" and "Step by step" are two modes with different controls.
- The teal sci-fi HUD styling does not match the landing page.

## Decisions

| # | Question | Decision |
|---|---|---|
| 1 | Who drives it | Both: a presenter can move fast, and every step explains itself to someone alone. |
| 2 | Modes | One guided flow. **Play** auto-advances with narration; manual stepping is always available. |
| 3 | Main stage | A flat network diagram. The globe is an opening overview. |
| 4 | Explanation depth | Plain language by default, with a **Simple / Expert** toggle for raw IDs and protocol detail. |
| 5 | Breaking things | **Break** is a headline stage. Breakable targets glow and preview their impact before the click. |
| 6 | Deep panels | Move into an Evidence area with tabs that unlock as stages complete. |
| 7 | Backend | Frontend first. The probe below found no missing data. |
| 8 | Layout | A stepper on top, with the diagram and a "what just happened" panel side by side, and Evidence tabs below. |
| 9 | Diagram direction | Vertical, sky to ground: satellites, then gateways, terminals, clients. |
| 10 | Step mapping | Six stages over the eight backend steps (table below). Recover takes two clicks. |
| 11 | Globe | Changed after PR 1: the globe stays as a permanent second view. A Graph / Globe switch sits above the network, and both views show the same link states and accept the same clicks. |
| 12 | Play pacing | Narration on screen only. 6–8 s hold per stage, a longer hold on the plan, and pause, resume and skip throughout. |
| 13 | Custom topology | "Build your own" stays as a second start next to "Use example network", restyled, and runs the same six stages. |
| 14 | Delivery | Three PRs, each usable on its own. |

## Data check (live backend, example network)

The example network has 3 satellites, 3 gateways, 6 terminals, 4 clients, 10 routes, 5 failure domains and 4 key providers. Each stage's numbers come from these responses:

| Call | Returns | Used for |
|---|---|---|
| `GET /api/topology/risks` | 3 findings: `client_id`, `route_ids`, `finding` (SPOF, single route, false redundancy), `severity`, `message` | Detect: pulse shared weak points, highlight their routes |
| `POST /api/security/scan` | Per-route plaintext findings, including the receiver observation (`plaintext_canary_seen`, `observed_hops`). 1 route in the example. | Detect: links glow ember, "1 of 10 routes sends readable traffic" |
| `POST /api/security/protect` + `retest` | Retest returns per-route `data_cipher` and `key_source`, plus a verdict | Protect: links turn gold, and QKD and PQC links are told apart; "0 of 10 readable" |
| (gap) wire bytes | The captured bytes on the wire (`wire_preview`: readable canary before, ciphertext after) are only returned by `/api/lab/demo` events, not by the staged scan or retest | Protect: the eavesdropper's view. Needs a small backend change (PR 2). |
| `GET /api/keys/status` | Key providers and their status | Protect: key source badges |
| `POST /api/incidents` | Target only | Break: impact is computed client-side from the topology routes that use the target |
| `POST /api/recovery/optimize` | `allocations` (route, Mbps, key source); `rejected_routes` with reasons (`CAPACITY_EXCEEDED`, `QKD_KEY_UNAVAILABLE`, `KEY_SOURCE_UNAVAILABLE`, `SATELLITE_*`, `GATEWAY_*`, `ALTERNATE_NOT_SELECTED`) | Recover: chosen routes light up, unrestored clients show a plain-language reason, "X of Y Mbps restored" |
| `POST /api/recovery/validate` | Per-route `observed_hops`, `receiver_outcome`, `payload_matches` | Validate: a packet travels hop by hop and each hop ticks |
| `POST /api/reports/generate` | Results, `restorations` (RTO), `evidence_refs`, `limitations` | Report: summary, then the Evidence tabs |

Every number is either returned by the API or computed from the topology plus the plan. The one backend gap is the wire bytes for the eavesdropper's view (PR 2).

## Stages

| Stage | Backend steps | Clicks | Animation | "What just happened" card (Simple) | Expert adds |
|---|---|---|---|---|---|
| **Detect** | scan | 1 | A sweep passes over every link. Plaintext links glow ember, and shared weak points pulse. | "We sent test traffic over every link. 1 of 10 routes arrived readable to anyone listening. 3 clients rely on links that share one weak point." | Route IDs, canary evidence, risk codes |
| **Protect** | protect, then retest automatically | 1 | Links turn gold and key bits flow along them. QKD and PQC links are marked differently. | "Every link now uses AES-256 keys. 6 get them from (emulated) quantum key distribution, the rest from post-quantum math. A retest confirmed 0 readable routes." | Cipher, key source per route, HKDF, ML-KEM-768 |
| **Break** | incident | 1 (pick a target) | Targets glow. Hovering shows the impact, and the chosen one goes dark like on the landing page. | Before the click: "Breaking SAT-A cuts 3 client links." After: "SAT-A is down. CL-GOV and CL-COM lost service." | Incident ID, failure-domain detail |
| **Recover** | optimize → review → execute | 2 | Candidate routes fan out, and the chosen ones light gold. A client left unrestored shows a lock. | Plan: "The optimizer can restore 3 of 4 clients (X of Y Mbps). CL-EMS is deliberately left down: its only quantum key source is gone, and its policy forbids weaker keys." After execute: "Traffic now runs on the new routes." | Allocations, every rejection reason, solver status |
| **Validate** | validate | 1 | A packet travels each recovered route and ticks every hop. | "We sent real frames over each new route. All 3 arrived intact, through exactly the hops the plan said." | Observed hops, receiver event IDs, payload digests |
| **Report** | report | 1 | Evidence tabs unlock in sequence. | "Report ready: what broke, what was restored, how fast, and the evidence for each claim." | RTO per client, limitations list |

Recover takes two clicks on purpose. Seeing the plan, including the client deliberately left down, before it runs is the most persuasive moment.

## Layout

```
┌──────────────────────────────────────────────────────────────┐
│ OrbitalShield   Detect ● ─ Protect ● ─ Break ○ ─ …   [▶ Play] │  stepper + Play + Simple/Expert
├──────────────────────────────────────┬───────────────────────┤
│                                      │ Stage card            │
│   ☐ SAT-A    ☐ SAT-B    ☐ SAT-C      │  what this step does  │
│      │  ╲       │                    │  [ Primary action ]   │
│   ▣ GW-FRA   ▣ GW-BTZ   ▣ GW-BUC     │  what just happened   │
│      │          │          │         │  why it matters ▾     │
│   ◫ T-…  ◫ T-…  ◫ T-…  ◫ T-…        │  findings (linked)    │
│      │          │          │         │                       │
│   ● CL-GOV  ● CL-CI  ● CL-EMS  …     │                       │
├──────────────────────────────────────┴───────────────────────┤
│ Evidence: [Findings] [Security report] [QKD] [SOC brief] …   │  tabs unlock by stage
└──────────────────────────────────────────────────────────────┘
```

- The stage card replaces today's device inspector. Clicking a device opens its details inside the card, and Esc returns to the stage.
- Findings in the card and in the Evidence tab highlight their routes on the diagram when hovered or clicked. Clicking a device or link shows its findings.
- The bottom-left readout from the landing page (Secure → Incident → Recovering → Restored) is reused as a live status chip.

## Network diagram

- An SVG with four layers, sky to ground: satellites, gateways, terminals, clients. The layout is deterministic from the topology, so a custom topology works too.
- A route is a path through satellite → gateway → terminal → client. Link states: idle, readable (ember), keyed QKD (gold, particles), keyed PQC (gold, dashed), down (dimmed), planned (gold outline), validated (gold plus hop ticks).
- Failure domains appear as a soft shared halo behind the devices that share them, so "false redundancy" is visible.
- The globe: on first load it shows Europe for about 2 s, then cross-fades into the diagram. It can be skipped and is never shown again in that session unless "View on globe" is clicked. The wheel no longer hijacks page scroll.

## Visual style

The landing page's look, adapted for a working tool (Operate mode):

- Ground `#16115E`, indigo `#3730AA` panels and rules, ember `#FF653F` only for actions and incident or readable states, gold `#FFC85C` for keyed, live and validated states, paper text, Made Tommy.
- Remove the HUD decoration: corner brackets, scanlines, all-caps kickers, notched panels and teal.
- Motion: one animation per stage result, roughly 600–1,200 ms, eased out. Reduced motion shows the end state instantly.
- DESIGN.md gets a Console section, replacing the line that says the console keeps its own look.

## Delivery

### PR 1: restyle and structure

- Landing tokens and type applied to the console. HUD decoration removed.
- Stepper with the six stages. `useStagedLab` is mapped to stages, with protect + retest chained and optimize/execute split.
- SVG network diagram showing static link states from the session data.
- Stage card with Simple copy and the "what just happened" numbers.
- The two modes collapse into one flow. "Use example network" and "Build your own" are the two starts.
- Done when: a first-time visitor can run all six stages, and after each one the diagram and card visibly change and say what happened.

### PR 2: interaction and motion

- Per-stage animations (sweep, keying, blackout, route fan-out, hop ticks).
- Findings and map linked both ways.
- Break targets with an impact preview. The incident readout chip is added.
- The quantum key source as a Break target (`qkd_unavailable`), drawn as its own device, so recovery has to choose between post-quantum keys and leaving a client down.
- Recover result states the key policy outcome: "All N restored clients still use keys their policy allows", and names any client moved from quantum to post-quantum keys and why.
- Eavesdropper's view after Protect and on any link: the readable test message before, the scrambled bytes after, the cipher and key source, and the tampered and replayed frames rejected. Backend: return `wire_preview` with each scan and retest observation.
- Globe polish: friendly client names on globe labels, and card copy that says "on the map" rather than "on the diagram" while the globe is showing.
- Done when: every finding can be located on the diagram, Break shows its impact before the click, and Protect shows the bytes an eavesdropper would see before and after.

### PR 3: depth and autoplay

- Evidence tabs (findings, security report, SOC brief, QKD, crypto benchmark, timeline), unlocking by stage and restyled.
- Play mode with narration, pacing, pause and skip.
- Simple / Expert toggle and term definitions (QKD, QBER, PQC, ML-KEM, SPOF, false redundancy, RTO).
- DESIGN.md console section, then a finish review.
- Done when: Play runs the whole story unattended in about 60 s, and Expert shows the raw evidence for every claim.

## Risks and open items

- Topologies built with the custom builder can be larger than the example. The diagram must stay readable at, say, 6 satellites and 12 clients, so test it with a generated large topology in PR 1.
- The SOC brief calls a model (`use_model=true`) and can be slow. Its tab should load lazily, with a clear pending state.
- Plain-language copy for every rejection reason code is a short mapping table. The copy should be checked against the optimizer's actual meanings.
- The example network's numbers (1 readable route, 3 shared-risk findings, 3 of 4 clients restored) come from one probe run. The UI must compute them, never hard-code them.
