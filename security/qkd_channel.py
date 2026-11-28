"""Physical LEO satellite -> optical ground station channel model (EMULATED).

A link budget feeding a pseudo-random BB84 emulation; not a physics simulation.
Simplifications: ideal single-photon source unless a DecoyConfig is set (then
an asymptotic weak-coherent-pulse decoy model, see qkd_emulator);
turbulence and scintillation are folded into fixed pointing and optics losses;
plane-parallel airmass; constant background per gate; no dead time, afterpulsing
or double-click handling; no finite-key analysis; pass geometry ignores Earth
rotation. All hardware values except those cited are ASSUMPTIONS, not EAGLE-1
specifications. A diffraction-limited 8 cm beam at 1550 nm is ~25 urad; the
10 urad default is Micius-like (Liao et al., arXiv:1707.00542).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

R_EARTH_KM = 6371.0
MU_KM3_S2 = 398600.4418
_T0 = {"clear": 0.80, "haze": 0.60, "cloud": 0.0}


class ChannelModel(BaseModel):
    """Link-budget parameters for a LEO downlink (see module docstring)."""

    model_config = ConfigDict(frozen=True)

    altitude_km: float = Field(default=550.0, ge=300.0, le=2000.0)
    tx_aperture_m: float = Field(default=0.08, gt=0.0)
    divergence_urad: float = Field(default=10.0, ge=0.0)
    rx_aperture_m: float = Field(default=0.60, gt=0.0)
    atmosphere: Literal["clear", "haze", "cloud"] = "clear"
    pointing_loss_db: float = Field(default=2.0, ge=0.0)
    rx_optics_loss_db: float = Field(default=3.0, ge=0.0)
    detector_efficiency: float = Field(default=0.60, gt=0.0, le=1.0)
    p_dark_night: float = Field(default=1e-6, ge=0.0, lt=1.0)
    p_dark_day: float = Field(default=2e-5, ge=0.0, lt=1.0)
    misalignment_e_d: float = Field(default=0.01, ge=0.0, lt=0.5)
    source_rate_hz: float = Field(default=1e9, gt=0.0)
    round_duration_s: float = Field(default=1.0, gt=0.0)
    min_elevation_deg: float = Field(default=10.0, ge=0.0, lt=90.0)
    default_elevation_deg: float = Field(default=30.0, gt=0.0, le=90.0)


class DecoyConfig(BaseModel):
    """Weak-coherent-pulse source with vacuum + weak decoy states (EMULATED).

    mu/nu are mean photon numbers of the signal and decoy pulses; p_* the
    probabilities that a pulse is signal/decoy/vacuum. estimator "decoy" uses
    the vacuum+weak decoy bounds (Ma-Qi-Zhao-Lo 2005); "naive" sends every
    pulse at mu and uses the ideal-source key formula. "naive" is DELIBERATELY
    INSECURE: it exists only to demonstrate the photon-number-splitting attack.
    """

    model_config = ConfigDict(frozen=True)

    mu: float = Field(default=0.5, gt=0.0, le=1.0)
    nu: float = Field(default=0.1, gt=0.0)
    p_mu: float = Field(default=0.70, ge=0.0)
    p_nu: float = Field(default=0.20, ge=0.0)
    p_vac: float = Field(default=0.10, ge=0.0)
    estimator: Literal["decoy", "naive"] = "decoy"

    @model_validator(mode="after")
    def _check(self) -> "DecoyConfig":
        if self.nu >= self.mu:
            raise ValueError("nu must be smaller than mu")
        if abs(self.p_mu + self.p_nu + self.p_vac - 1.0) > 1e-9:
            raise ValueError("p_mu + p_nu + p_vac must sum to 1")
        if self.p_mu <= 0.0:
            raise ValueError("p_mu must be positive")
        if self.estimator == "decoy" and (self.p_nu <= 0.0 or self.p_vac <= 0.0):
            raise ValueError("decoy estimator needs p_nu > 0 and p_vac > 0")
        return self


@dataclass(frozen=True)
class LinkBudget:
    """Result of :func:`link_budget`."""

    slant_km: float
    geo_db: float
    atm_db: float
    pointing_db: float
    optics_db: float
    detector_db: float
    eta: float
    eta_db: float
    p_dark: float
    p_det: float
    qber_model: float
    link_down: bool


def _db(x: float) -> float:
    return math.inf if x <= 0.0 else -10.0 * math.log10(x)


def link_budget(
    model: ChannelModel, elevation_deg: Optional[float], daylight: bool
) -> LinkBudget:
    """Pure link budget; no rng, no I/O."""
    t0 = _T0[model.atmosphere]
    p_dark = model.p_dark_day if daylight else model.p_dark_night
    down = t0 == 0.0 or elevation_deg is None or elevation_deg < model.min_elevation_deg
    eps = math.radians(elevation_deg) if elevation_deg is not None and elevation_deg > 0 else None
    if eps is None:
        return LinkBudget(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, math.inf, p_dark,
                          p_dark, 0.5, True)
    r = R_EARTH_KM + model.altitude_km
    slant = math.sqrt(r * r - (R_EARTH_KM * math.cos(eps)) ** 2) - R_EARTH_KM * math.sin(eps)
    d_beam = model.tx_aperture_m + slant * 1000.0 * model.divergence_urad * 1e-6
    eta_geo = min(1.0, (model.rx_aperture_m / d_beam) ** 2)
    eta_atm = t0 ** (1.0 / math.sin(eps))
    eta = (
        eta_geo * eta_atm
        * 10 ** (-model.pointing_loss_db / 10)
        * 10 ** (-model.rx_optics_loss_db / 10)
        * model.detector_efficiency
    )
    p_signal = eta * (1 - p_dark)
    p_det = 1 - (1 - eta) * (1 - p_dark)
    qber = (model.misalignment_e_d * p_signal + 0.5 * p_dark) / p_det
    return LinkBudget(
        slant_km=slant, geo_db=_db(eta_geo), atm_db=_db(eta_atm),
        pointing_db=model.pointing_loss_db, optics_db=model.rx_optics_loss_db,
        detector_db=_db(model.detector_efficiency), eta=eta, eta_db=_db(eta),
        p_dark=p_dark, p_det=p_det, qber_model=qber, link_down=down,
    )


class PassSchedule(BaseModel):
    """One overhead pass: elevation versus time (Earth rotation ignored)."""

    model_config = ConfigDict(frozen=True)

    start_s: float
    max_elevation_deg: float = Field(gt=0.0, le=90.0)
    altitude_km: float = Field(default=550.0, ge=300.0, le=2000.0)
    min_elevation_deg: float = Field(default=10.0, ge=0.0, lt=90.0)
    daylight: bool = False

    def _gamma(self, eps_deg: float) -> float:
        r = R_EARTH_KM + self.altitude_km
        e = math.radians(eps_deg)
        return math.pi / 2 - e - math.asin(R_EARTH_KM * math.cos(e) / r)

    @property
    def _omega(self) -> float:
        return math.sqrt(MU_KM3_S2 / (R_EARTH_KM + self.altitude_km) ** 3)

    @property
    def half_s(self) -> float:
        g_min = self._gamma(self.max_elevation_deg)
        g_mask = self._gamma(self.min_elevation_deg)
        return math.acos(math.cos(g_mask) / math.cos(g_min)) / self._omega

    @property
    def duration_s(self) -> float:
        return 2 * self.half_s

    def elevation_at(self, t: float) -> Optional[float]:
        """Elevation in degrees at time t, or None outside the pass."""
        half = self.half_s
        tau = t - self.start_s - half
        if abs(tau) > half:
            return None
        r = R_EARTH_KM + self.altitude_km
        cos_g = math.cos(self._gamma(self.max_elevation_deg)) * math.cos(self._omega * tau)
        sin_g = math.sqrt(max(0.0, 1 - cos_g * cos_g))
        return math.degrees(math.atan2(cos_g - R_EARTH_KM / r, sin_g))
