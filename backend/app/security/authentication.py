"""ML-DSA-65 signing, verification, and trusted verification keys.

P4-05 was not present in this repository when P4-06 began, so this module
provides the minimal ML-DSA-65 capability required by the authenticated
handshake. It is intentionally not a general signature-provider
abstraction.

Security notes:

* Private signing keys stay inside :class:`MLDSASigningKey`; they are
  never exported, logged, or included in representations.
* :class:`TrustStore` verification keys must be provisioned out of band,
  before any handshake message is processed. Handshake messages never add
  trust.
* Verification failures are reported explicitly; there is no fallback
  algorithm and no "trust on first use".
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from app.security.pqc import PQCError, PQCUnavailableError

try:
    import oqs  # type: ignore[import-not-found]
except (Exception, SystemExit) as exc:  # noqa: BLE001 - report the real failure
    oqs = None  # type: ignore[assignment]
    _OQS_IMPORT_ERROR: Optional[BaseException] = exc
else:
    _OQS_IMPORT_ERROR = None

ALGORITHM_ML_DSA_65 = "ML-DSA-65"

# NIST FIPS 204 standardized object sizes for ML-DSA-65.
MLDSA65_PUBLIC_KEY_BYTES = 1952
MLDSA65_SECRET_KEY_BYTES = 4032
MLDSA65_SIGNATURE_BYTES = 3309
MLDSA65_NIST_LEVEL = 3

LIBRARY_NAME = "liboqs-python"

__all__ = [
    "ALGORITHM_ML_DSA_65",
    "LIBRARY_NAME",
    "MLDSA65_NIST_LEVEL",
    "MLDSA65_PUBLIC_KEY_BYTES",
    "MLDSA65_SECRET_KEY_BYTES",
    "MLDSA65_SIGNATURE_BYTES",
    "AuthenticationError",
    "InvalidSignatureEncodingError",
    "InvalidVerificationKeyError",
    "MLDSASigningKey",
    "SignatureContextClosedError",
    "SignatureKeyGenerationError",
    "SignatureVerificationError",
    "SigningError",
    "TrustStore",
    "UnknownIdentityError",
    "UnsupportedSignatureAlgorithmError",
    "validate_identity",
    "verify_signature",
]


class AuthenticationError(PQCError):
    """Base class for ML-DSA-65 authentication errors."""


class UnsupportedSignatureAlgorithmError(AuthenticationError, ValueError):
    """The requested signature algorithm is not supported."""


class SignatureContextClosedError(AuthenticationError):
    """An operation was attempted on a closed signing context."""


class SignatureKeyGenerationError(AuthenticationError):
    """ML-DSA-65 key generation failed."""


class SigningError(AuthenticationError):
    """ML-DSA-65 signing failed."""


class InvalidVerificationKeyError(AuthenticationError, ValueError):
    """A verification key is not bytes of the standardized length."""


class InvalidSignatureEncodingError(AuthenticationError, ValueError):
    """A signature is not bytes of the standardized length."""


class SignatureVerificationError(AuthenticationError):
    """A well-formed signature did not verify against the trusted key."""


class UnknownIdentityError(AuthenticationError):
    """No trusted verification key is configured for the identity."""


def _unavailable_message() -> str:
    if _OQS_IMPORT_ERROR is None:
        return "PQC library unavailable (liboqs-python module not imported)"
    return (
        "PQC library unavailable "
        f"({type(_OQS_IMPORT_ERROR).__name__}: {_OQS_IMPORT_ERROR})"
    )


def _require_available() -> Any:
    if oqs is None:
        raise PQCUnavailableError(_unavailable_message())
    try:
        enabled = bool(oqs.is_sig_enabled(ALGORITHM_ML_DSA_65))
    except Exception as exc:  # noqa: BLE001
        raise PQCUnavailableError(
            f"Could not query {ALGORITHM_ML_DSA_65} availability"
        ) from exc
    if not enabled:
        raise PQCUnavailableError(
            f"{ALGORITHM_ML_DSA_65} is not enabled in the installed liboqs build"
        )
    return oqs


def validate_identity(identity: str, field_name: str = "identity") -> str:
    """Validate an endpoint identifier used in trust and handshake state."""
    if not isinstance(identity, str):
        raise AuthenticationError(
            f"{field_name} must be a string, got {type(identity).__name__}"
        )
    if not identity:
        raise AuthenticationError(f"{field_name} must not be empty")
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in identity):
        raise AuthenticationError(
            f"{field_name} must not contain control characters"
        )
    return identity


def _validate_verification_key(public_key: bytes) -> None:
    if not isinstance(public_key, bytes):
        raise InvalidVerificationKeyError(
            f"Verification key must be bytes, got {type(public_key).__name__}"
        )
    if len(public_key) != MLDSA65_PUBLIC_KEY_BYTES:
        raise InvalidVerificationKeyError(
            f"ML-DSA-65 verification key must be "
            f"{MLDSA65_PUBLIC_KEY_BYTES} bytes, got {len(public_key)}"
        )


class MLDSASigningKey:
    """ML-DSA-65 signing context owned by one endpoint.

    The secret key is retained inside the liboqs context and is never
    exported. Use as a context manager to guarantee native cleanup::

        with MLDSASigningKey.generate() as key:
            public_key = key.public_key
            signature = key.sign(message)
    """

    def __init__(self, algorithm: str = ALGORITHM_ML_DSA_65) -> None:
        if algorithm != ALGORITHM_ML_DSA_65:
            raise UnsupportedSignatureAlgorithmError(
                f"Unsupported algorithm {algorithm!r}; this module supports "
                f"{ALGORITHM_ML_DSA_65!r} only"
            )
        library = _require_available()
        try:
            self._context: Optional[Any] = library.Signature(algorithm)
        except Exception as exc:  # noqa: BLE001
            raise AuthenticationError(
                "Could not initialize ML-DSA-65 signing context"
            ) from exc
        self._algorithm = algorithm
        self._closed = False
        self._public_key: Optional[bytes] = None

    @classmethod
    def generate(cls) -> "MLDSASigningKey":
        """Create a signing context with a fresh ML-DSA-65 key pair."""
        key = cls()
        try:
            key.generate_keypair()
        except Exception:
            key.close()
            raise
        return key

    def generate_keypair(self) -> bytes:
        """Generate a key pair and return the verification (public) key."""
        context = self._require_open("generate a key pair")
        try:
            public_key = context.generate_keypair()
        except Exception as exc:  # noqa: BLE001
            raise SignatureKeyGenerationError(
                "ML-DSA-65 key generation failed"
            ) from exc
        if len(public_key) != MLDSA65_PUBLIC_KEY_BYTES:
            raise AuthenticationError(
                "ML-DSA-65 public key length mismatch: expected "
                f"{MLDSA65_PUBLIC_KEY_BYTES}, observed {len(public_key)}"
            )
        self._public_key = public_key
        return public_key

    @property
    def public_key(self) -> bytes:
        """Return the verification (public) key."""
        if self._public_key is None:
            raise AuthenticationError(
                "No ML-DSA-65 key pair has been generated"
            )
        return self._public_key

    def sign(self, message: bytes) -> bytes:
        """Sign a message with the private key held by this context."""
        context = self._require_open("sign")
        if self._public_key is None:
            raise AuthenticationError(
                "No ML-DSA-65 key pair has been generated"
            )
        if not isinstance(message, bytes):
            raise SigningError(
                f"Message must be bytes, got {type(message).__name__}"
            )
        try:
            signature = context.sign(message)
        except Exception as exc:  # noqa: BLE001
            raise SigningError("ML-DSA-65 signing failed") from exc
        if len(signature) != MLDSA65_SIGNATURE_BYTES:
            raise SigningError(
                "ML-DSA-65 signature length mismatch: expected "
                f"{MLDSA65_SIGNATURE_BYTES}, observed {len(signature)}"
            )
        return signature

    def metadata(self) -> Dict[str, object]:
        """Return non-sensitive algorithm metadata."""
        context = self._require_open("read metadata")
        library = _require_available()
        details = dict(context.details)
        return {
            "algorithm": str(details["name"]),
            "library": LIBRARY_NAME,
            "library_version": library.oqs_python_version(),
            "native_library_version": library.oqs_version(),
            "algorithm_version": str(details["version"]),
            "nist_level": int(details["claimed_nist_level"]),
            "public_key_bytes": int(details["length_public_key"]),
            "secret_key_bytes": int(details["length_secret_key"]),
            "signature_bytes": int(details["length_signature"]),
        }

    def close(self) -> None:
        """Release native resources. Calling it more than once is safe."""
        if self._closed:
            return
        self._closed = True
        context = self._context
        self._context = None
        if context is not None:
            context.free()

    def _require_open(self, action: str) -> Any:
        if self._closed or self._context is None:
            raise SignatureContextClosedError(
                f"Cannot {action}: ML-DSA-65 signing context is closed"
            )
        return self._context

    def __enter__(self) -> "MLDSASigningKey":
        if self._closed:
            raise SignatureContextClosedError(
                "Cannot enter a closed ML-DSA-65 signing context"
            )
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def __repr__(self) -> str:
        return (
            f"MLDSASigningKey(algorithm={self._algorithm!r}, "
            f"keypair_generated={self._public_key is not None}, "
            f"closed={self._closed})"
        )


def verify_signature(
    public_key: bytes,
    message: bytes,
    signature: bytes,
) -> bool:
    """Verify an ML-DSA-65 signature with a trusted verification key.

    Returns ``False`` for a well-formed signature that does not verify.
    Raises for malformed keys, signatures, or unavailable liboqs.
    """
    library = _require_available()
    _validate_verification_key(public_key)
    if not isinstance(message, bytes):
        raise AuthenticationError(
            f"Message must be bytes, got {type(message).__name__}"
        )
    if not isinstance(signature, bytes):
        raise InvalidSignatureEncodingError(
            f"Signature must be bytes, got {type(signature).__name__}"
        )
    if len(signature) != MLDSA65_SIGNATURE_BYTES:
        raise InvalidSignatureEncodingError(
            f"ML-DSA-65 signature must be {MLDSA65_SIGNATURE_BYTES} bytes, "
            f"got {len(signature)}"
        )
    try:
        with library.Signature(ALGORITHM_ML_DSA_65) as verifier:
            return bool(verifier.verify(message, signature, public_key))
    except Exception as exc:  # noqa: BLE001
        raise AuthenticationError("ML-DSA-65 verification failed") from exc


class TrustStore:
    """Out-of-band provisioned mapping of identity to verification key.

    Handshake messages are never allowed to add or replace trust entries.
    """

    def __init__(
        self,
        keys: Optional[Mapping[str, bytes]] = None,
    ) -> None:
        self._keys: Dict[str, bytes] = {}
        for identity, public_key in (keys or {}).items():
            self.add(identity, public_key)

    def add(self, identity: str, public_key: bytes) -> None:
        """Add or replace a trusted verification key out of band."""
        validate_identity(identity)
        _validate_verification_key(public_key)
        self._keys[identity] = public_key

    def verification_key(self, identity: str) -> bytes:
        """Return the trusted verification key or raise for unknown peers."""
        validate_identity(identity)
        try:
            return self._keys[identity]
        except KeyError as exc:
            raise UnknownIdentityError(
                f"No trusted verification key for identity {identity!r}"
            ) from exc

    def __contains__(self, identity: object) -> bool:
        return isinstance(identity, str) and identity in self._keys

    def __repr__(self) -> str:
        return f"TrustStore(identities={sorted(self._keys)})"
