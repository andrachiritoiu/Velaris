#!/usr/bin/env python3
"""C3-ORBIT P5 terminal demo: emulated QKD (BB84-lite) and key management.

QKD here is EMULATED (pseudo-random simulation), not real quantum hardware.
Usage: python scripts/qkd_demo.py [--seed N] [--no-color]
Key bytes are never printed.
"""
from __future__ import annotations

import argparse
import random
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from security.key_manager import KeyManager  # noqa: E402
from security.key_provider import (  # noqa: E402
    KeyMaterial, KeyNotFound, KeyProvider, KeySource, KeyUnavailable,
)
from security.pqc_bridge import (  # noqa: E402
    EndpointRoutedPQCProvider, build_lab_pqc, pqc_available,
)
from security.qkd_channel import ChannelModel, link_budget  # noqa: E402
from security.qkd_emulator import QKDLink, QKDLinkConfig, RoundResult  # noqa: E402
from security.qkd_scenarios import (  # noqa: E402
    DEMO_LINKS, ScenarioClock, build_demo_manager, build_pass_manager,
    run_qkd_loss_scenario, run_satellite_pass_scenario,
)

PLACEHOLDER_BANNER = "PQC: PLACEHOLDER (not ML-KEM) - P4 PQC/liboqs unavailable"
PASS_ELEVATIONS = (11.0, 20.0, 30.0, 40.0, 50.0, 58.0)
_ANSI = re.compile(r"\033\[[0-9;]*m")
_C = {"b": "\033[1m", "r": "\033[31m", "g": "\033[32m", "y": "\033[33;1m", "c": "\033[36m"}


class PlaceholderPQCProvider:
    """DEMO-ONLY stand-in for P4. NOT ML-KEM, NOT post-quantum: random bytes."""

    def __init__(self, seed: int = 0) -> None:
        self._rng = random.Random(f"placeholder-pqc|{seed}")
        self._issued: dict[str, tuple[str, bytes]] = {}
        self._n = 0

    @property
    def source(self) -> KeySource:
        return KeySource.PQC

    def is_available(self, link_id: str) -> bool:
        return True

    def get_key(self, link_id: str, requester_id: str) -> KeyMaterial:
        self._n += 1
        kid = f"placeholder-pqc-{self._n}"
        key = self._rng.randbytes(32)
        self._issued[kid] = (link_id, key)
        return KeyMaterial(key_id=kid, source=KeySource.PQC, link_id=link_id,
                           created_at=0.0, key=key)

    def get_key_by_id(self, link_id: str, key_id: str, requester_id: str,
                      handshake: bytes | None = None) -> KeyMaterial:
        entry = self._issued.pop(key_id, None)
        if entry is None or entry[0] != link_id:
            raise KeyNotFound("key not found")
        return KeyMaterial(key_id=key_id, source=KeySource.PQC, link_id=link_id,
                           created_at=0.0, key=entry[1])


REAL_BANNER = "PQC: real ML-KEM-768 + ML-DSA-65 (P4 provider, in-memory lab transport)"


def find_real_pqc_provider(clock: Any = None) -> EndpointRoutedPQCProvider | None:
    """Build P4's real PQC for the demo links, or None if liboqs/P4 is unavailable."""
    if not pqc_available():
        return None
    links = {c.link_id: (c.endpoint_a, c.endpoint_b) for c in DEMO_LINKS}
    try:
        return build_lab_pqc(links, clock=clock)
    except KeyUnavailable:
        return None


class Out:
    """Tiny printer with optional ANSI colour and aligned tables."""

    def __init__(self, color: bool) -> None:
        self.color = color

    def paint(self, text: str, style: str) -> str:
        return f"{_C[style]}{text}\033[0m" if self.color else text

    def line(self, text: str = "") -> None:
        print(text)

    def header(self, text: str) -> None:
        print()
        print(self.paint(f"=== {text} ===", "b"))

    def table(self, head: list[str], rows: list[list[str]]) -> None:
        def vis(t: str) -> int:
            return len(_ANSI.sub("", t))

        widths = [max(vis(r[i]) for r in [head, *rows]) for i in range(len(head))]

        def fmt(r: list[str]) -> str:
            return "  ".join(c + " " * (w - vis(c)) for c, w in zip(r, widths))

        print(self.paint(fmt(head), "c"))
        print("  ".join("-" * w for w in widths))
        for r in rows:
            print(fmt(r))


def _cfg(link_id: str, seed: int, **kw: Any) -> QKDLinkConfig:
    return QKDLinkConfig(link_id=link_id, endpoint_a="GW-FRA", endpoint_b="QKD-SAT-LEO1",
                         seed=seed, **kw)


def _round_row(label: str, r: RoundResult) -> list[str]:
    q = "-" if r.qber_estimate is None else f"{r.qber_estimate * 100:.1f}%"
    return [label, str(r.raw_bits), str(r.sifted_bits), q, str(r.leak_ec_bits),
            str(len(r.keys_a)), f"ABORT: {r.abort_reason}" if r.aborted else "ok"]


ROUND_HEAD = ["case", "raw", "sifted", "QBER", "EC leak", "keys", "result"]


def step_clean(o: Out, seed: int) -> None:
    o.header("[A] BB84 round on a clean link (2% channel error)")
    r = QKDLink(_cfg("DEMO-CLEAN", seed)).run_round()
    o.table(ROUND_HEAD, [_round_row("clean", r)])
    o.line(f"final key bits: {r.final_key_bits} (32-byte keys; bytes never printed)")


def step_eve(o: Out, seed: int) -> None:
    o.header("[B] Eavesdropper (intercept-resend) -> QBER ~25% -> abort")
    link = QKDLink(_cfg("DEMO-EVE", seed))
    link.eavesdropper = True
    r = link.run_round()
    o.table(ROUND_HEAD, [_round_row("Eve", r)])
    o.line(o.paint("Abort threshold is 11% QBER: no key is produced.", "y"))


def step_mitm(o: Out, seed: int) -> None:
    o.header("[C] MITM on the classical channel -> authentication failure")
    link = QKDLink(_cfg("DEMO-MITM", seed))
    link.mitm_classical = True
    r = link.run_round()
    o.table(ROUND_HEAD, [_round_row("MITM", r)])
    o.line("A public message was altered in transit; the HMAC-SHA3-256 tag mismatched.")


def step_pass(o: Out, seed: int) -> None:
    o.header("[D] Satellite pass: elevation vs link budget (assumed hardware)")
    ch = ChannelModel()
    rows: list[list[str]] = []
    for el in PASS_ELEVATIONS:
        link = QKDLink(_cfg("DEMO-PASS", seed, channel=ch))
        link.elevation_deg = el
        r = link.run_round()
        b = link_budget(ch, el, False)
        q = "-" if r.qber_estimate is None else f"{r.qber_estimate * 100:.2f}%"
        rows.append([f"{el:.0f} deg", f"{b.eta_db:.1f}", q,
                     f"{r.projected_key_bits / 1000:.0f}",
                     f"ABORT: {r.abort_reason}" if r.aborted else "ok"])
    o.table(["elevation", "loss dB", "QBER", "proj. kbit/s", "result"], rows)
    o.line("Projected = keys from the simulated sample scaled to the full 1 s round.")


def _make_clock() -> Any:
    state = {"t": 1_000_000.0}

    def clock() -> float:
        state["t"] += 0.01
        return state["t"]

    return clock


def step_scenario(o: Out, seed: int, pqc: KeyProvider, clock: Any) -> KeyManager:
    o.header("[E] Five demo clients through the QKD-loss scenario")
    km = build_demo_manager(pqc, clock=clock)
    rep = run_qkd_loss_scenario(km)
    for st in rep.steps:
        ls = st.link_status
        o.line()
        o.line(o.paint(f"step: {st.step}", "b")
               + f"  (online={ls.online}, eve_flag={ls.eavesdropper_flag}, "
               f"pool={ls.pool_available}, last_abort={ls.last_abort_reason})")
        rows = []
        for c in st.outcomes:
            if not c.served:
                res = o.paint("BLOCKED", "r")
            elif c.source is KeySource.QKD:
                res = o.paint("QKD", "g")
            else:
                res = o.paint("PQC (fallback)" if c.is_fallback else "PQC", "y")
            rows.append([c.client_id, res,
                         "-" if c.peer_fetched is None else str(c.peer_fetched),
                         "yes" if c.requires_new_session else "no"])
        o.table(["client", "outcome", "peer fetched", "new session"], rows)
    return km


def step_audit(o: Out, km: KeyManager) -> bool:
    o.header("[F] Audit log")
    counts: dict[str, int] = {}
    for e in km.audit.events():
        counts[e.event] = counts.get(e.event, 0) + 1
    o.table(["event", "count"], [[k, str(v)] for k, v in sorted(counts.items())])
    ok = km.audit.verify()
    o.line(f"chain verify(): {ok}")
    o.line(f"head hash: {km.audit.head()[:16]}... (HMAC keyed per run, so it differs run to run)")
    return ok


def step_sat_pass(o: Out, pqc: KeyProvider) -> None:
    o.header("[G] Satellite pass: keys banked in the pass, spent after it")
    clock = ScenarioClock()
    km = build_pass_manager(pqc, clock=clock)
    rep = run_satellite_pass_scenario(km, clock)
    rows = []
    for st in rep.steps:
        if st.t_s % 60.0:
            continue
        rows.append([f"{st.t_s:.0f}", "-" if st.elevation_deg is None else f"{st.elevation_deg:.0f}",
                     "-" if st.qber is None else f"{st.qber * 100:.1f}%", str(st.keys_added),
                     str(st.pool_available), str(st.served_qkd), str(st.served_pqc)])
    o.table(["t (s)", "elev deg", "QBER", "keys added", "pool", "served QKD", "served PQC"], rows)
    o.line(f"first_qkd_t_s: {rep.first_qkd_t_s}  reserve_exhausted_t_s: {rep.reserve_exhausted_t_s}"
           f"  (totals: {rep.totals.served_qkd} QKD, {rep.totals.served_pqc} PQC)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="C3-ORBIT P5 QKD terminal demo (EMULATED QKD)")
    ap.add_argument("--seed", type=int, default=7, help="seed for the standalone BB84 rounds")
    ap.add_argument("--no-color", action="store_true", help="disable ANSI colours")
    args = ap.parse_args(argv)
    o = Out(color=not args.no_color and sys.stdout.isatty())

    o.line(o.paint("C3-ORBIT P5: QKD key management demo", "b"))
    o.line(o.paint("QKD is EMULATED (pseudo-random simulation), not real quantum hardware.", "y"))
    clock = _make_clock()
    real = find_real_pqc_provider(clock)
    pqc: KeyProvider
    if real is None:
        pqc = PlaceholderPQCProvider(args.seed)
        o.line(o.paint(PLACEHOLDER_BANNER, "r"))
    else:
        pqc = real
        o.line(REAL_BANNER)
    try:
        step_clean(o, args.seed)
        step_eve(o, args.seed)
        step_mitm(o, args.seed)
        step_pass(o, args.seed)
        km = step_scenario(o, args.seed, pqc, clock)
        ok = step_audit(o, km)
        step_sat_pass(o, pqc)
    finally:
        if real is not None:
            real.close()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
