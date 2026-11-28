"""Reusable ML-KEM-768 post-quantum key-establishment provider.

This module is the only P4 component that talks to the Open Quantum Safe
liboqs Python bindings. Application code (the future session manager, P5
key management, P6 secure communications) consumes the small interface
below and does not depend on liboqs details.

Scope of P4-03:

* ML-KEM-768 availability and safe algorithm metadata.
* Receiver-owned key-pair generation.
* Sender-side encapsulation.
* Receiver-side decapsulation.
* Input validation, consistent errors, and context lifecycle management.

Out of scope (later tasks): HKDF session-key derivation, ML-DSA
authentication, authenticated handshakes, session management, QKD
integration, and AES-256-GCM payload encryption.

Security notes:

* Private keys stay inside :class:`MLKEMReceiver`; they are never
  exported, logged, or included in object representations.
* Shared secrets are wrapped in :class:`SharedSecret`, whose
  representation is redacted. Internal consumers call ``reveal()``
  explicitly.
* Python cannot guarantee secure zeroization of immutable ``bytes``
  copies. liboqs cleanses the native private-key buffer when the context
  is freed, but Python-side copies may remain in memory until garbage
  collection. This provider documents that limitation; it does not solve
  it.
* ML-KEM is unauthenticated. Successful decapsulation does not prove the
  sender's identity and does not, by itself, prove that both endpoints
  obtained the same secret. Authentication and key confirmation belong
  to later tasks.
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

try:
    import oqs  # type: ignore[import-not-found]
except (Exception, SystemExit) as exc:  # noqa: BLE001 - report the real failure
    oqs = None  # type: ignore[assignment]
    _OQS_IMPORT_ERROR: Optional[BaseException] = exc
else:
    _OQS_IMPORT_ERROR = None

ALGORITHM_ML_KEM_768 = "ML-KEM-768"

# NIST FIPS 203 standardized object sizes for ML-KEM-768.
MLKEM768_PUBLIC_KEY_BYTES = 1184
MLKEM768_SECRET_KEY_BYTES = 2400
MLKEM768_CIPHERTEXT_BYTES = 1088
MLKEM768_SHARED_SECRET_BYTES = 32
MLKEM768_NIST_LEVEL = 3

LIBRARY_NAME = "liboqs-python"

__all__ = [
    "ALGORITHM_ML_KEM_768",
    "LIBRARY_NAME",
    "MLKEM768_CIPHERTEXT_BYTES",
    "MLKEM768_NIST_LEVEL",
    "MLKEM768_PUBLIC_KEY_BYTES",
    "MLKEM768_SECRET_KEY_BYTES",
    "MLKEM768_SHARED_SECRET_BYTES",
    "AlgorithmMetadata",
    "ContextClosedError",
    "DecapsulationError",
    "EncapsulationError",
    "EncapsulationResult",
    "InvalidCiphertextError",
    "InvalidPublicKeyError",
    "KeyGenerationError",
    "KeyPairNotGeneratedError",
    "MLKEMProvider",
    "MLKEMReceiver",
    "PQCError",
    "PQCUnavailableError",
    "ProviderInitializationError",
    "SharedSecret",
    "UnexpectedOutputSizeError",
    "UnsupportedAlgorithmError",
]


class PQCError(Exception):
    """Base class for all P4 cryptographic provider errors."""


class PQCUnavailableError(PQCError):
    """The PQC library or ML-KEM-768 is unavailable."""


class UnsupportedAlgorithmError(PQCError, ValueError):
    """The requested algorithm is not supported by this MVP provider."""


class ProviderInitializationError(PQCError):
    """A provider or receiver context could not be initialized."""


class ContextClosedError(PQCError):
    """An operation was attempted on a closed receiver context."""


class KeyPairNotGeneratedError(PQCError):
    """The receiver has no key pair yet; call generate_keypair() first."""


class InvalidPublicKeyError(PQCError, ValueError):
    """The encapsulation key is not bytes of the standardized length."""


class InvalidCiphertextError(PQCError, ValueError):
    """The KEM ciphertext is not bytes of the standardized length."""


class KeyGenerationError(PQCError):
    """The cryptographic library failed to generate a key pair."""


class EncapsulationError(PQCError):
    """The cryptographic library failed to encapsulate a shared secret."""


class DecapsulationError(PQCError):
    """The cryptographic library failed to decapsulate a shared secret."""


class UnexpectedOutputSizeError(PQCError):
    """A library output did not match the standardized FIPS 203 size."""


class SharedSecret:
    """Opaque wrapper for a KEM shared secret.

    The representation never includes secret bytes. Authorized internal
    components (for example the future HKDF module in P4-04) call
    :meth:`reveal` explicitly.

    Equality is intentionally not implemented: use :meth:`matches` so
    comparisons are constant-time and shared secrets are not exposed.
    """

    __slots__ = ("_value",)

    def __init__(self, value: bytes) -> None:
        if not isinstance(value, bytes):
            raise TypeError("SharedSecret value must be bytes")
        self._value = value

    def __len__(self) -> int:
        return len(self._value)

    def reveal(self) -> bytes:
        """Return the raw secret bytes for an authorized internal consumer."""
        return self._value

    def matches(self, other: "SharedSecret") -> bool:
        """Compare two secrets in constant time without revealing them."""
        if not isinstance(other, SharedSecret):
            raise TypeError("Can only compare SharedSecret with SharedSecret")
        return hmac.compare_digest(self._value, other._value)

    def __repr__(self) -> str:
        return f"SharedSecret(<redacted>, {len(self._value)} bytes)"

    __str__ = __repr__


@dataclass(frozen=True)
class EncapsulationResult:
    """Sender-side output of one ML-KEM-768 encapsulation.

    ``ciphertext`` is public and must be sent to the receiver.
    ``shared_secret`` is secret and is redacted from the representation.
    """

    ciphertext: bytes
    shared_secret: SharedSecret = field(repr=False)

    def __repr__(self) -> str:
        return (
            "EncapsulationResult("
            f"ciphertext=<{len(self.ciphertext)} bytes>, "
            "shared_secret=<redacted>)"
        )


@dataclass(frozen=True)
class AlgorithmMetadata:
    """Non-sensitive ML-KEM-768 metadata safe for logging and APIs."""

    algorithm: str
    library: str
    library_version: str
    native_library_version: str
    algorithm_version: str
    available: bool
    nist_level: int
    public_key_bytes: int
    secret_key_bytes: int
    ciphertext_bytes: int
    shared_secret_bytes: int

    def as_dict(self) -> Dict[str, object]:
        """Return a plain dictionary containing only non-secret metadata."""
        return {
            "algorithm": self.algorithm,
            "library": self.library,
            "library_version": self.library_version,
            "native_library_version": self.native_library_version,
            "algorithm_version": self.algorithm_version,
            "available": self.available,
            "nist_level": self.nist_level,
            "public_key_bytes": self.public_key_bytes,
            "secret_key_bytes": self.secret_key_bytes,
            "ciphertext_bytes": self.ciphertext_bytes,
            "shared_secret_bytes": self.shared_secret_bytes,
        }


def _validate_public_key(public_key: bytes) -> None:
    if not isinstance(public_key, bytes):
        raise InvalidPublicKeyError(
            f"Public key must be bytes, got {type(public_key).__name__}"
        )
    if len(public_key) != MLKEM768_PUBLIC_KEY_BYTES:
        raise InvalidPublicKeyError(
            f"Public key must be {MLKEM768_PUBLIC_KEY_BYTES} bytes, "
            f"got {len(public_key)}"
        )


def _validate_ciphertext(ciphertext: bytes) -> None:
    if not isinstance(ciphertext, bytes):
        raise InvalidCiphertextError(
            f"KEM ciphertext must be bytes, got {type(ciphertext).__name__}"
        )
    if len(ciphertext) != MLKEM768_CIPHERTEXT_BYTES:
        raise InvalidCiphertextError(
            f"KEM ciphertext must be {MLKEM768_CIPHERTEXT_BYTES} bytes, "
            f"got {len(ciphertext)}"
        )


def _unavailable_message() -> str:
    if _OQS_IMPORT_ERROR is None:
        return "PQC library unavailable (liboqs-python module not imported)"
    return (
        "PQC library unavailable "
        f"({type(_OQS_IMPORT_ERROR).__name__}: {_OQS_IMPORT_ERROR})"
    )


class MLKEMReceiver:
    """Receiver-owned ML-KEM-768 context.

    The decapsulation (private) key is held only by the underlying liboqs
    context and is never exported by this class. Each instance owns an
    independent native context. Use as a context manager to guarantee
    release of native resources::

        with provider.create_receiver() as receiver:
            public_key = receiver.generate_keypair()
            ...
    """

    def __init__(self, algorithm: str = ALGORITHM_ML_KEM_768) -> None:
        if algorithm != ALGORITHM_ML_KEM_768:
            raise UnsupportedAlgorithmError(
                f"Unsupported algorithm {algorithm!r}; this provider supports "
                f"{ALGORITHM_ML_KEM_768!r} only"
            )
        if oqs is None:
            raise PQCUnavailableError(_unavailable_message())
        try:
            enabled = bool(oqs.is_kem_enabled(algorithm))
        except Exception as exc:  # noqa: BLE001
            raise PQCUnavailableError(
                f"Could not query {algorithm} availability"
            ) from exc
        if not enabled:
            raise PQCUnavailableError(
                f"{algorithm} is not enabled in the installed liboqs build"
            )

        try:
            self._kem: Optional[Any] = oqs.KeyEncapsulation(algorithm)
        except Exception as exc:  # noqa: BLE001
            raise ProviderInitializationError(
                "Could not initialize ML-KEM-768 receiver context"
            ) from exc

        self._algorithm = algorithm
        self._closed = False
        self._public_key: Optional[bytes] = None

    def generate_keypair(self) -> bytes:
        """Generate a fresh key pair and return the encapsulation (public) key.

        The decapsulation (private) key remains inside this receiver.
        """
        self._require_open("generate a key pair")
        try:
            public_key = self._kem.generate_keypair()
        except Exception as exc:  # noqa: BLE001
            raise KeyGenerationError("ML-KEM-768 key generation failed") from exc

        if len(public_key) != MLKEM768_PUBLIC_KEY_BYTES:
            raise UnexpectedOutputSizeError(
                "Public key size mismatch: expected "
                f"{MLKEM768_PUBLIC_KEY_BYTES}, observed {len(public_key)}"
            )
        self._public_key = public_key
        return public_key

    @property
    def public_key(self) -> bytes:
        """Return the encapsulation (public) key generated by this receiver.

        Public keys are not secret, so this remains readable after the
        receiver is closed. It is unavailable until ``generate_keypair()``
        has succeeded.
        """
        if self._public_key is None:
            raise KeyPairNotGeneratedError(
                "No ML-KEM key pair has been generated for this receiver"
            )
        return self._public_key

    def decapsulate(self, ciphertext: bytes) -> SharedSecret:
        """Recover the shared secret from a KEM ciphertext.

        Input validation rejects wrong types and lengths. A well-formed
        but modified ciphertext is handled by ML-KEM implicit rejection:
        liboqs normally returns a different 32-byte secret instead of
        raising. Successful decapsulation does not prove sender identity
        or key confirmation.
        """
        self._require_open("decapsulate")
        if self._public_key is None:
            raise KeyPairNotGeneratedError(
                "No ML-KEM key pair has been generated for this receiver"
            )
        _validate_ciphertext(ciphertext)

        try:
            shared_secret = self._kem.decap_secret(ciphertext)
        except Exception as exc:  # noqa: BLE001
            raise DecapsulationError(
                "ML-KEM-768 decapsulation failed"
            ) from exc

        if len(shared_secret) != MLKEM768_SHARED_SECRET_BYTES:
            raise UnexpectedOutputSizeError(
                "Shared secret size mismatch: expected "
                f"{MLKEM768_SHARED_SECRET_BYTES}, observed {len(shared_secret)}"
            )
        return SharedSecret(shared_secret)

    def close(self) -> None:
        """Release native resources. Calling it more than once is safe."""
        if self._closed:
            return
        self._closed = True
        kem = self._kem
        self._kem = None
        if kem is not None:
            kem.free()

    def __enter__(self) -> "MLKEMReceiver":
        if self._closed:
            raise ContextClosedError(
                "Cannot enter a closed ML-KEM receiver context"
            )
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def _require_open(self, action: str) -> None:
        if self._closed or self._kem is None:
            raise ContextClosedError(
                f"Cannot {action}: ML-KEM receiver context is closed"
            )

    def __repr__(self) -> str:
        return (
            f"MLKEMReceiver(algorithm={self._algorithm!r}, "
            f"keypair_generated={self._public_key is not None}, "
            f"closed={self._closed})"
        )


class MLKEMProvider:
    """Reusable ML-KEM-768 provider for sender- and receiver-side operations.

    The provider itself holds no native cryptographic context and keeps no
    secret state. Sender-side encapsulation uses a short-lived liboqs
    context internally; receiver-side state is owned by
    :class:`MLKEMReceiver`.
    """

    ALGORITHM = ALGORITHM_ML_KEM_768

    def __init__(self, algorithm: str = ALGORITHM_ML_KEM_768) -> None:
        if algorithm != ALGORITHM_ML_KEM_768:
            raise UnsupportedAlgorithmError(
                f"Unsupported algorithm {algorithm!r}; this provider supports "
                f"{ALGORITHM_ML_KEM_768!r} only"
            )
        self._algorithm = algorithm
        self._require_available()

    @staticmethod
    def is_available() -> bool:
        """Return True when liboqs is importable and ML-KEM-768 is enabled."""
        if oqs is None:
            return False
        try:
            return bool(oqs.is_kem_enabled(ALGORITHM_ML_KEM_768))
        except Exception:  # noqa: BLE001
            return False

    def metadata(self) -> AlgorithmMetadata:
        """Return non-sensitive algorithm and library metadata."""
        self._require_available()
        try:
            with oqs.KeyEncapsulation(self._algorithm) as kem:
                details = dict(kem.details)
        except Exception as exc:  # noqa: BLE001
            raise ProviderInitializationError(
                "Could not read ML-KEM-768 algorithm metadata"
            ) from exc
        self._validate_metadata(details)

        return AlgorithmMetadata(
            algorithm=str(details["name"]),
            library=LIBRARY_NAME,
            library_version=oqs.oqs_python_version(),
            native_library_version=oqs.oqs_version(),
            algorithm_version=str(details["version"]),
            available=True,
            nist_level=int(details["claimed_nist_level"]),
            public_key_bytes=int(details["length_public_key"]),
            secret_key_bytes=int(details["length_secret_key"]),
            ciphertext_bytes=int(details["length_ciphertext"]),
            shared_secret_bytes=int(details["length_shared_secret"]),
        )

    def create_receiver(self) -> MLKEMReceiver:
        """Create an independent receiver context with no key pair yet."""
        self._require_available()
        return MLKEMReceiver(algorithm=self._algorithm)

    def encapsulate(self, public_key: bytes) -> EncapsulationResult:
        """Encapsulate a fresh shared secret for a receiver's public key.

        The receiver's private key is not needed. The returned KEM
        ciphertext is public; the returned shared secret is wrapped in
        :class:`SharedSecret`.
        """
        self._require_available()
        _validate_public_key(public_key)

        try:
            with oqs.KeyEncapsulation(self._algorithm) as sender:
                ciphertext, shared_secret = sender.encap_secret(public_key)
        except Exception as exc:  # noqa: BLE001
            raise EncapsulationError(
                "ML-KEM-768 encapsulation failed"
            ) from exc

        if len(ciphertext) != MLKEM768_CIPHERTEXT_BYTES:
            raise UnexpectedOutputSizeError(
                "KEM ciphertext size mismatch: expected "
                f"{MLKEM768_CIPHERTEXT_BYTES}, observed {len(ciphertext)}"
            )
        if len(shared_secret) != MLKEM768_SHARED_SECRET_BYTES:
            raise UnexpectedOutputSizeError(
                "Sender shared secret size mismatch: expected "
                f"{MLKEM768_SHARED_SECRET_BYTES}, observed {len(shared_secret)}"
            )
        return EncapsulationResult(
            ciphertext=ciphertext,
            shared_secret=SharedSecret(shared_secret),
        )

    def _require_available(self) -> None:
        if oqs is None:
            raise PQCUnavailableError(_unavailable_message())
        try:
            enabled = bool(oqs.is_kem_enabled(self._algorithm))
        except Exception as exc:  # noqa: BLE001
            raise PQCUnavailableError(
                f"Could not query {self._algorithm} availability"
            ) from exc
        if not enabled:
            raise PQCUnavailableError(
                f"{self._algorithm} is not enabled in the installed liboqs build"
            )

    @staticmethod
    def _validate_metadata(details: Dict[str, Any]) -> None:
        expected_sizes = {
            "length_public_key": MLKEM768_PUBLIC_KEY_BYTES,
            "length_secret_key": MLKEM768_SECRET_KEY_BYTES,
            "length_ciphertext": MLKEM768_CIPHERTEXT_BYTES,
            "length_shared_secret": MLKEM768_SHARED_SECRET_BYTES,
        }
        for field_name, expected_size in expected_sizes.items():
            observed = details.get(field_name)
            if observed != expected_size:
                raise UnexpectedOutputSizeError(
                    f"Algorithm metadata {field_name} mismatch: "
                    f"expected {expected_size}, observed {observed}"
                )
        if details.get("claimed_nist_level") != MLKEM768_NIST_LEVEL:
            raise ProviderInitializationError(
                "ML-KEM-768 metadata reports unexpected NIST level: "
                f"expected {MLKEM768_NIST_LEVEL}, "
                f"observed {details.get('claimed_nist_level')}"
            )
