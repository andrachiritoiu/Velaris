# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary: security and operations teams at satellite operators and at EU critical-infrastructure operators who depend on satellite links (energy, emergency services, government). They are evaluating whether their links can be detected as unprotected, protected with quantum-resistant keys, and recovered automatically when a satellite, gateway or key source fails.

Secondary: CASSINI hackathon judges, who score originality, technical depth and real-world relevance from a short visit and a live demo.

## Identity

VELARIS: *Turning signals into decisions.*

- **Mission:** To protect critical infrastructure through intelligent security assessment, threat awareness and guided response.
- **Vision:** A world where every critical connection is visible, understood and resilient.
- **Purpose:** Turning complex threats into clear decisions and effective action.
- **Loop:** Detect: See what's exposed before anyone else does. Protect: Quantum-safe, before quantum arrives. Recover: Reroute in seconds, not days. Validate: Proof, not promises.

## Product Purpose

VELARIS is a lab that runs the full security and recovery loop for satellite links: detect plaintext and false redundancy, protect links with emulated-QKD or post-quantum keys, inject an incident, compute an optimal recovery plan, execute it and prove delivery with captured evidence. Success is a visitor who understands the loop in seconds and opens the live console.

## Positioning

Recovery and key policy are decided together: the optimizer only restores a client on a route whose key source its policy allows, and never silently downgrades a QKD-only client to weaker crypto. Every step leaves receiver-side evidence rather than a claim.

## Operating Context

Hackathon demo: a FastAPI backend in lab mode and the React console (P7) on a laptop, walked through step by step or as a one-click full demo. All topology, satellites, gateways and clients are fictional/synthetic.

## Capabilities and Constraints

- Detect: plaintext scan per route, P2 graph risks (single point of failure, single route, false redundancy via shared failure domains such as Galileo timing sites).
- Protect: AES-256-GCM sessions keyed by emulated BB84 QKD (11% QBER abort threshold) or ML-KEM-768; HKDF-SHA-256 derivation; tamper-evident hash-chained key audit log.
- Recover: OR-Tools CP-SAT optimizer, priority-lexicographic, deterministic.
- Validate/Report: per-route delivery evidence, RTO/SLA report.
- QKD is emulated, not hardware. Must always be labelled as such.

## Brand Commitments

- Name: VELARIS. Font: Made Tommy (MadeType, personal-use licence; commercial use needs a paid licence).
- Palette for marketing surfaces: `ui-docs/color_palette.txt` (#16115E, #3730AA, #FF653F, #FFC85C).
- Landing-page reference supplied by the user: Alethia's 3D scroll landing page (floating object over a deep single-colour ground).

## Evidence on Hand

- Lab benchmark (synthetic topology, SAT-A lost + QKD exhausted): of 110 Mbps demanded by 5 clients, the optimizer restores 75 Mbps (3 clients, 0 violations); policy-aware greedy restores 30 Mbps (1 client); policy-blind failover restores 50 Mbps (2 clients) with 1 policy violation (`optimizer/benchmark.py`, `tests/optimizer/test_optimizer.py`).
- Sourced public incidents: KA-SAT cyberattack 24 Feb 2022 (about 5,800 Enercon wind turbines lost remote monitoring); ~123,000 flights affected by GNSS jamming over the Baltic in Jan–Apr 2025 (joint report to ICAO); Europol on harvest-now-decrypt-later.
- No customers, testimonials, pricing or deployments exist. Never invent them.

## Product Principles

1. Prove, don't claim: every security statement maps to evidence the lab captured.
2. Never silently downgrade: policy beats availability.
3. Honest labelling: emulated QKD and synthetic topology are named as such.
4. Recovery is a decision, not a failover: priority, capacity and key policy are solved together.
