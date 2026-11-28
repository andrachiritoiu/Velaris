---
name: OrbitalShield
description: Satellite links that stay secure when the sky fails.
colors:
  night: "#16115E"
  indigo: "#3730AA"
  ember: "#FF653F"
  ember-hover: "#FF7A58"
  gold: "#FFC85C"
  paper: "#FFF4E6"
  paper-soft: "rgba(255, 244, 230, 0.78)"
  paper-faint: "rgba(255, 244, 230, 0.62)"
  rule: "rgba(115, 108, 230, 0.42)"
  night-veil: "rgba(22, 17, 94, 0.9)"
  indigo-wash: "rgba(55, 48, 170, 0.6)"
typography:
  display:
    fontFamily: "Made Tommy, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(2.7rem, 5.6vw, 5.6rem)"
    fontWeight: 700
    lineHeight: 1.02
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "Made Tommy, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(2.1rem, 3.7vw, 3.7rem)"
    fontWeight: 700
    lineHeight: 1.06
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Made Tommy, ui-sans-serif, system-ui, sans-serif"
    fontSize: "22px"
    fontWeight: 700
    letterSpacing: "-0.01em"
  lede:
    fontFamily: "Made Tommy, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(18px, 1.35vw, 21px)"
    fontWeight: 400
    lineHeight: 1.6
  body:
    fontFamily: "Made Tommy, ui-sans-serif, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "Made Tommy, ui-sans-serif, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 500
    lineHeight: 1.45
rounded:
  chip: "5px"
  readout: "14px"
  panel: "16px"
  pill: "999px"
spacing:
  gutter: "clamp(20px, 5vw, 80px)"
  row: "18px"
  step: "22px"
  heading-gap: "28px"
  actions-gap: "40px"
  section-static: "96px"
  section: "120px"
components:
  button-primary:
    backgroundColor: "{colors.ember}"
    textColor: "{colors.night}"
    rounded: "{rounded.pill}"
    padding: "14px 22px 13px"
  button-primary-hover:
    backgroundColor: "{colors.ember-hover}"
    textColor: "{colors.night}"
  button-primary-small:
    backgroundColor: "{colors.ember}"
    textColor: "{colors.night}"
    rounded: "{rounded.pill}"
    padding: "11px 16px 10px"
  link-quiet:
    textColor: "{colors.paper}"
  nav-scrolled:
    backgroundColor: "rgba(22, 17, 94, 0.92)"
    textColor: "{colors.paper-soft}"
    padding: "18px clamp(20px, 5vw, 80px)"
  readout:
    backgroundColor: "{colors.night-veil}"
    textColor: "{colors.paper}"
    typography: "{typography.label}"
    rounded: "{rounded.readout}"
    padding: "14px 18px 15px"
    width: "min(380px, calc(100vw - 2 * var(--gutter)))"
  proof-panel:
    backgroundColor: "{colors.night}"
    textColor: "{colors.paper}"
    rounded: "{rounded.panel}"
    padding: "clamp(28px, 4vw, 52px)"
  chart-bar-track:
    backgroundColor: "{colors.indigo-wash}"
    rounded: "{rounded.pill}"
    height: "10px"
  chart-bar-lead:
    backgroundColor: "{colors.gold}"
    rounded: "{rounded.pill}"
    height: "10px"
---

# Design System: OrbitalShield

## Overview

**Creative North Star: "Dusk Over the Island"**

**Scope.** This visual world belongs to the marketing landing page at `/` (`p7-dashboard/src/landing/`). The lab console at `/console` keeps its own existing look: the user chose to leave the console palette unchanged. Do not repaint the console with these tokens; a console restyle is a separate, explicit decision.

One floating rock island hangs over a deep single-colour ground (night, everywhere). A low ember sun lights one flank, indigo dusk the other, and a gold beam joins a ground-station dish to a satellite overhead. The visitor's scroll scrubs one choreographed story: the link is secure, the satellite fails, a second satellite takes over with policy-respecting keys, the island recedes behind the benchmark, and the page closes on a single action. Copy sits beside the island, never on it; the camera pushes the island right or left of the text per section.

The surface is spare and lit rather than decorated. Text is warm off-white on night, structure comes from thin indigo rules, and the only saturated colour on any screen is the ember action, the gold live values, and the scene's own light. Honesty is part of the look: the live readout carries "Lab simulation" on every state, and QKD is always written as emulated.

**Key Characteristics:**
- One ground colour (night) behind everything, including the 3D fog.
- Two-temperature light: ember key, indigo fill, on opposite diagonals.
- Made Tommy at every size, bold and tightly tracked for headings.
- Thin indigo rules instead of cards; one bordered panel at most per section.
- One action, the ember pill "Open the live console".
- A scroll-scrubbed 3D story with a lockstep status readout (Secure, Incident, Recovering, Restored).

## Colors

A dusk palette from `ui-docs/color_palette.txt`: one deep ground, one cool structural indigo, one hot action colour and one warm signal colour.

### Primary
- **Ember** (`ember`): the one action (the "Open the live console" pill, full and small), the Incident and Recovering readout states, policy-violation numbers in the proof table, and the 3D key light and beam sheath. Hover lifts it to **Ember Hover** (`ember-hover`).

### Secondary
- **Gold** (`gold`): live and good values. The link beam core, key-bit particles, the Secure and Restored readout dot, lit How-it-works step markers, the leading bar in the proof table, `<strong>` highlights in copy, link underlines, the brand mark, the focus ring and text selection.

### Tertiary
- **Indigo** (`indigo`): cool fill. The scrollbar thumb, the 3D hemisphere sky light, the inline code chip background, and (as **Indigo Wash**, `indigo-wash`) the empty track of each proof bar. Hairline **Rule** (`rule`) is a lighter indigo used for every divider and border.

### Neutral
- **Night** (`night`): the ground. Page, html/body, scene fog, the proof panel, the footer. **Night Veil** (`night-veil`) backs the floating readout; the scrolled nav uses night at 0.92.
- **Paper** (`paper`): headings, primary text, numbers.
- **Paper Soft** (`paper-soft`): lede, nav links, list items, secondary table labels.
- **Paper Faint** (`paper-faint`): sources, notes, footer, table headers, unlit steps, readout detail lines and non-lead bars.

### Named Rules
**The One Ground Rule.** Night is the only background. Sections do not change colour; depth comes from the 3D scene and fog, not from alternating bands.

**The Ember Is the Action Rule.** Ember means "act" or "something broke". It appears on the console button and on incident or violation states, nowhere else in the chrome.

**The Gold Means Live Rule.** Gold marks the link, the keys and values that are good right now. It is never a button fill.

## Typography

**Display Font:** Made Tommy (MadeType), with `ui-sans-serif, system-ui, sans-serif` fallback
**Body Font:** Made Tommy
**Label/Mono Font:** Made Tommy; numbers use `font-variant-numeric: tabular-nums` in the readout and the proof table.

**Character:** A rounded geometric grotesque used for everything. Bold and tightly tracked at display sizes it reads friendly and confident; at body size it stays plain.

Licence: Made Tommy is a personal-use licence (`p7-dashboard/public/fonts/LICENSE.txt`, declared in `p7-dashboard/src/styles.css` at weights 300, 400, 500 and 600–700). Commercial use needs a paid licence.

### Hierarchy
- **Display** (700, clamp 2.7–5.6rem, 1.02, -0.03em): the hero headline only, three lines on desktop, balanced wrap.
- **Headline** (700, clamp 2.1–3.7rem, 1.06, -0.025em): one per section, 28px below.
- **Title** (700, 22px, -0.01em): How-it-works step names.
- **Lede** (400, clamp 18–21px, 1.6): the hero subline in paper soft. The Problem story paragraph runs at 19px.
- **Body** (400, 17px, 1.6): paragraphs, capped at 62ch.
- **Label** (500, 13px): proof table headers, readout lines. Sources, notes and the footer run at 14px; the readout state line is 15px bold with a 12px "Lab simulation" tag.

### Named Rules
**The One Family Rule.** Made Tommy at every size. Hierarchy comes from size, weight (400/500/700) and tracking, never from a second family or a system display face.

**The No Kicker Rule.** Section headings stand alone: no eyebrow or kicker label above them, no gradient text.

## Layout

- **Stage:** a fixed full-viewport WebGL canvas sits behind all content (z-index 0) and fades in over 1.6s once the GLB loads. Sections scroll over it at z-index 1; the readout floats at 2 and the nav at 3.
- **Sections:** each section is at least one viewport tall, vertically centred, padded 120px top and bottom with a side gutter of clamp(20px, 5vw, 80px). Copy columns are 560px wide (hero 700px, proof 880px). Sections alternate left and right copy (hero left, Problem right, How left, Security right); the camera's `shift` puts the island on the opposite side.
- **Hero:** copy anchored low (flex-end, 22vh bottom padding), then the ember pill and a quiet "See how it works" link (gap 18px 28px, 40px above).
- **Proof:** centred, the only section with a bordered panel; the island recedes behind it.
- **Close:** 90vh, a single heading, one sentence and the ember pill.
- **Breakpoint, 760px:** below it the nav links hide, the small console button shortens to "Live console", and proof rows become a stacked grid with units ("clients", "violations") appended via `data-unit`.
- **Static mode:** phones (<760px), `prefers-reduced-motion`, or no WebGL. No canvas and no Lenis. Sections drop their min-height to 96px padding, and the hero becomes a column: copy, then the still render `island-still.png` (max 720px), then the readout in flow beneath it.

## Elevation & Depth

Depth belongs to the 3D scene. The 2D layer is flat: panels separate by a 1px rule border on night, not by shadow.

**The 3D world.** Source `design/landing/orbitalshield-island.blend`, baked textures in `design/landing/textures/` (albedo, AO, normal). Runtime asset `p7-dashboard/public/landing/orbitalshield-island.glb` (about 2 MB; budget under 3 MB). The static fallback `p7-dashboard/public/landing/island-still.png` is a Blender EEVEE render of the same scene.

**Lighting.** The rock albedo is baked neutral grey-violet; all of its colour comes from the lights. An ember key (intensity 4.6) sits on one diagonal, an indigo fill (#4a42d6, 2.8) on the opposite one, so every camera stop sees a warm flank and a cool flank. A faint gold rim (0.9) and an indigo-over-night hemisphere sky (0.35) complete it. Renderer: AgX tone mapping at exposure 1.15, sRGB output.

**Atmosphere.** A night FogExp2 (density 0.032) pushes far rocks back in value. An ember light-pool sprite (radial gradient, 0.9 opacity) sits behind the island on the sun side, re-placed every frame, and fades out while the proof table holds the screen (stage 3.4 to 3.8), returning for the close.

**Scroll story.** One stage value (0 to 5, one per section) drives camera, objects and readout, eased toward its target exponentially. Camera keyframes orbit the island: hero 0°, incident -24°, recovery 48°, quantum 84°, proof 140° pulled back to radius 21, close 190° at radius 24. SatA's beam flickers from 0.5 and fails by 1.0, SatA's LED goes dark and the satellite tumbles away (0.7 to 1.7); SatB moves in (1.4 to 2.35) and its beam fades up (2.15 to 2.55); gold and ember key-bit particles stream along it (2.6 to 3.0, out by 4.4) while the beam core dims; island and debris drift slows to rest at the close.

### Shadow Vocabulary
- **Ember glow** (`box-shadow: 0 10px 30px -12px rgba(255, 101, 63, 0.75)`; hover `0 16px 34px -12px rgba(255, 101, 63, 0.85)`): the console pill only. It reads as ember light spilling onto the ground, not as lift.
- **Status halo** (`box-shadow: 0 0 0 4px rgba(255, 200, 92, 0.2)` gold, `0 0 0 4px rgba(255, 101, 63, 0.25)` ember; lit steps `0 0 0 5px rgba(255, 200, 92, 0.18)`): a flat ring around a status dot.

### Named Rules
**The Two Temperatures Rule.** Colour in the 3D world comes only from light: ember key and indigo fill on opposite diagonals over a neutral albedo. Do not paint colour into the rock texture.

**The Border-Not-Shadow Rule.** The readout, the scrolled nav and the proof panel are separated by a 1px rule border on night. No drop shadows, no blur, no glass.

## Shapes

Rounded and soft, echoing the typeface. Actions are full pills (999px). The readout has 14px corners, the proof panel 16px, inline code 5px and the focus ring 6px. Proof bars are 10px pill tracks. Status markers are circles (9px readout dot, 12px step ring). Everything else is open: lists and tables are divided by 1px horizontal rules, with no boxes around them.

## Components

### Buttons
- **Shape:** full pill (999px).
- **Primary:** ember fill, night text, 700 weight at 16px, 14px 22px 13px padding, trailing arrow icon, ember glow shadow. Label is always "Open the live console", linking to `/console`.
- **Hover / Focus:** lifts 2px with a deeper glow and a lighter ember; the arrow nudges 3px right. Focus is a 2px gold outline at 4px offset.
- **Small:** the nav variant, 14px text, 11px 16px 10px padding; reads "Live console" under 760px.
- **Quiet link:** paper text with a 2px gold underline at 6px offset, turning gold on hover. Used once, for "See how it works".

### Navigation
Fixed thin bar: shield mark in gold and "OrbitalShield" (19px, 700) left, three section links (How it works, Security, Proof; 15px, paper soft, paper on hover) and the small console pill right. Transparent at the top; after 24px of scroll it fills with night at 0.92 and gains a rule border. Links scroll smoothly through Lenis.

### Live Link Readout (signature)
A small panel showing route, cipher, key source and state, labelled "Lab simulation" on every state. States change in lockstep with the scroll story:
- **Secure** (gold dot): CL-GOV on R:GW-FRA:SAT-A:T-GOV-1, AES-256-GCM, key source QKD (emulated).
- **Incident** (ember dot, stepped pulse): SAT-A lost, CL-GOV link down.
- **Recovering** (ember dot, pulse): CP-SAT plan, policy check, no QKD-only downgrade.
- **Restored** (gold dot): CL-GOV on R:GW-BTZ:SAT-B:T-GOV-2, key source QKD (emulated), ACCEPTED.

By mode: on desktop it is fixed bottom-left at the gutter, 380px wide; from the proof stage onward (stage above 3.55, or at page end) it fades down and out. In static mode it sits in flow under the still render. It is an `aria-live="polite"` region.

### Step List
How it works: four steps (Detect, Protect, Recover, Validate) divided by rules, each with a ring marker. Steps light up as the recovery plays in 3D: the ring fills gold with a halo and the text moves from paper faint to paper soft, title to paper.

### Proof Bar Table
A real `<table>`, not stat cards: strategy, restored bandwidth bar, clients, policy violations. Bars scale to the 110 Mbps demand (`width = mbps / 110`). The OrbitalShield row leads in paper bold with a gold bar; the other rows use paper-faint bars. A non-zero violation count is ember bold. Tabular numerals throughout. Under 760px each row restacks into a grid.

### Fact List
Problem section: a rule-divided list of sourced facts with gold `<strong>` figures, followed by a 14px paper-faint sources line.

## Do's and Don'ts

### Do:
- **Do** keep night (#16115E) as the only ground, in CSS and in the 3D fog.
- **Do** light the island only with the ember key and indigo fill on opposite diagonals, over the neutral grey-violet albedo.
- **Do** keep one primary action, the ember pill "Open the live console" to `/console`, repeated in the nav, hero and close.
- **Do** label the readout "Lab simulation" on every state and name QKD as emulated wherever it appears.
- **Do** show comparisons as a rule-divided bar table scaled to the real demand (110 Mbps).
- **Do** separate floating UI with a 1px rule border on night.
- **Do** fall back to the static still and an in-flow readout for phones under 760px, reduced motion and no WebGL.
- **Do** keep the GLB under 3 MB and rebake it from `design/landing/orbitalshield-island.blend`.

### Don't:
- **Don't** apply this palette to the `/console` lab console; it keeps its existing look by the user's choice.
- **Don't** add eyebrow or kicker labels above headings, or gradient text.
- **Don't** use glass, backdrop blur or drop shadows to lift panels.
- **Don't** build card grids or rows of stat cards.
- **Don't** add a second call to action, a contact form or a "talk to sales" button.
- **Don't** invent customers, testimonials, prices or deployments.
- **Don't** use green, starfields or globes; the world is a dusk island, not a space backdrop.
