"""P4-02 automated ML-KEM-768 (FIPS 203) smoke tests.

These tests exercise the real liboqs implementation; cryptographic
operations are never mocked. Shared secrets are compared only inside the
test process and are never printed, persisted, or returned elsewhere.

Scope: functional key establishment only. Authenticated handshakes,
identity verification, HKDF key derivation, payload encryption, and
session management are out of scope and are covered by later tasks.
"""

from __future__ import annotations

import hmac

import oqs

ALGORITHM = "ML-KEM-768"

# Standardized object sizes from NIST FIPS 203 for ML-KEM-768.
EXPECTED_PUBLIC_KEY_BYTES = 1184
EXPECTED_SECRET_KEY_BYTES = 2400
EXPECTED_CIPHERTEXT_BYTES = 1088
EXPECTED_SHARED_SECRET_BYTES = 32
EXPECTED_NIST_LEVEL = 3

INDEPENDENT_SESSIONS = 3
REPEATED_ROUND_TRIPS = 20


def _new_kem() -> "oqs.KeyEncapsulation":
    """Create an independent ML-KEM-768 context."""
    return oqs.KeyEncapsulation(ALGORITHM)


def test_tc01_ml_kem_768_availability() -> None:
    """TC-01: ML-KEM-768 is supported and can be initialized."""
    assert ALGORITHM in oqs.get_enabled_kem_mechanisms()
    with _new_kem() as kem:
        assert kem.details["name"] == ALGORITHM
        assert kem.details["claimed_nist_level"] == EXPECTED_NIST_LEVEL


def test_tc02_key_generation_public_key_size() -> None:
    """TC-02: key generation succeeds and the public key has FIPS 203 size."""
    with _new_kem() as receiver:
        public_key = receiver.generate_keypair()
        assert len(public_key) == EXPECTED_PUBLIC_KEY_BYTES
        # Private-key length is read from metadata; the key is not exported.
        assert receiver.details["length_secret_key"] == EXPECTED_SECRET_KEY_BYTES


def test_tc03_encapsulation_sizes() -> None:
    """TC-03: encapsulation yields a 1088-byte ciphertext and 32-byte secret."""
    with _new_kem() as receiver, _new_kem() as sender:
        public_key = receiver.generate_keypair()
        ciphertext, sender_secret = sender.encap_secret(public_key)
        assert len(ciphertext) == EXPECTED_CIPHERTEXT_BYTES
        assert len(sender_secret) == EXPECTED_SHARED_SECRET_BYTES


def test_tc04_decapsulation_shared_secret_size() -> None:
    """TC-04: decapsulation of a valid ciphertext yields a 32-byte secret."""
    with _new_kem() as receiver, _new_kem() as sender:
        public_key = receiver.generate_keypair()
        ciphertext, _ = sender.encap_secret(public_key)
        receiver_secret = receiver.decap_secret(ciphertext)
        assert len(receiver_secret) == EXPECTED_SHARED_SECRET_BYTES


def test_tc05_shared_secrets_match() -> None:
    """TC-05: sender and receiver independently obtain the same secret."""
    with _new_kem() as receiver, _new_kem() as sender:
        public_key = receiver.generate_keypair()
        ciphertext, sender_secret = sender.encap_secret(public_key)
        receiver_secret = receiver.decap_secret(ciphertext)
        assert hmac.compare_digest(sender_secret, receiver_secret)


def test_tc06_independent_sessions() -> None:
    """TC-06: fresh sessions match internally and do not reuse secrets."""
    shared_secrets = []
    for session_index in range(INDEPENDENT_SESSIONS):
        with _new_kem() as receiver, _new_kem() as sender:
            public_key = receiver.generate_keypair()
            ciphertext, sender_secret = sender.encap_secret(public_key)
            receiver_secret = receiver.decap_secret(ciphertext)
            assert hmac.compare_digest(sender_secret, receiver_secret), (
                f"session {session_index} did not establish a matching secret"
            )
            shared_secrets.append(sender_secret)

    # A small sample only catches accidental reuse in this wiring; it does
    # not constitute an evaluation of the underlying RNG.
    assert len(set(shared_secrets)) == INDEPENDENT_SESSIONS


def test_tc07_repeated_round_trips() -> None:
    """TC-07: 20 independent round trips all establish matching secrets."""
    for iteration in range(REPEATED_ROUND_TRIPS):
        with _new_kem() as receiver, _new_kem() as sender:
            public_key = receiver.generate_keypair()
            ciphertext, sender_secret = sender.encap_secret(public_key)
            receiver_secret = receiver.decap_secret(ciphertext)
            assert hmac.compare_digest(sender_secret, receiver_secret), (
                f"round trip {iteration} did not establish a matching secret"
            )
