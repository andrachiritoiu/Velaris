import copy
import pickle

import pytest
from pydantic import ValidationError

from security.key_provider import (
    KEY_SIZE_BYTES,
    DowngradeBlocked,
    InvalidKeyMaterial,
    KeyExhausted,
    KeyManagementError,
    KeyMaterial,
    KeyNotFound,
    KeyProvider,
    KeySource,
    KeyUnavailable,
    PolicyViolation,
)

SECRET = bytes(range(KEY_SIZE_BYTES))


def make_key(
    key: object = SECRET,
    key_id: str = "k-1",
    source: KeySource = KeySource.QKD,
    link_id: str = "L1",
    expires_at: object = 160.0,
) -> KeyMaterial:
    return KeyMaterial(
        key_id=key_id, source=source, link_id=link_id,
        created_at=100.0, expires_at=expires_at, key=key,  # type: ignore[arg-type]
    )


def assert_no_secret(text: str, secret: bytes = SECRET) -> None:
    assert secret.hex() not in text
    assert repr(secret)[2:-1][:16] not in text


def test_key_bytes_never_in_repr_str_or_dump():
    km = make_key()
    for text in (repr(km), str(km), km.model_dump_json(), str(km.model_dump())):
        assert_no_secret(text)
    assert "key" not in km.model_dump()


@pytest.mark.parametrize("size", [0, 16, 31, 33, 64])
def test_wrong_key_length_rejected_without_leaking(size):
    leaky = b"\xab" * size
    with pytest.raises(InvalidKeyMaterial) as exc:
        make_key(key=leaky)
    assert "ab" * 4 not in str(exc.value)


@pytest.mark.parametrize("bad", ["a" * KEY_SIZE_BYTES, bytearray(KEY_SIZE_BYTES), None, 7])
def test_non_bytes_key_rejected(bad):
    with pytest.raises(InvalidKeyMaterial):
        make_key(key=bad)


@pytest.mark.parametrize("expires", [100.0, 50.0, float("nan"), float("inf"), "soon"])
def test_bad_expiry_rejected_without_leaking_valid_key(expires):
    with pytest.raises(InvalidKeyMaterial) as exc:
        make_key(expires_at=expires)
    assert_no_secret(str(exc.value))


def test_field_errors_never_carry_the_key():
    with pytest.raises(ValidationError) as exc:
        KeyMaterial(key_id=123, source="nope", link_id="L1",  # type: ignore[arg-type]
                    created_at=100.0, key=SECRET)
    for text in (str(exc.value), exc.value.json(), repr(exc.value.errors())):
        assert_no_secret(text)


def test_is_expired():
    km = make_key()
    assert not km.is_expired(159.9)
    assert km.is_expired(160.0)
    assert not make_key(expires_at=None).is_expired(1e12)


def test_metadata_has_no_secret():
    meta = make_key().metadata()
    assert meta.size_bytes == KEY_SIZE_BYTES
    assert meta.source is KeySource.QKD
    assert "key" not in type(meta).model_fields
    assert_no_secret(meta.model_dump_json())


def test_handshake_is_public_metadata():
    km = KeyMaterial(key_id="k", source=KeySource.PQC, link_id="L", created_at=1.0,
                     key=SECRET, handshake=b"ct")
    assert km.metadata().handshake == b"ct"


def test_key_material_is_immutable():
    km = make_key()
    with pytest.raises(ValidationError):
        km.key_id = "other"  # type: ignore[misc]


def test_equality_and_hash():
    a, b = make_key(), make_key()
    assert a == b
    assert a != make_key(key=b"\x01" * KEY_SIZE_BYTES)
    assert hash(a) == hash(make_key(key=b"\x01" * KEY_SIZE_BYTES))  # hash ignores secret


@pytest.mark.parametrize("dup", [pickle.dumps, copy.copy, copy.deepcopy,
                                 lambda k: k.model_copy()])
def test_cannot_be_duplicated(dup):
    with pytest.raises(TypeError):
        dup(make_key())


def test_error_hierarchy():
    for err in (InvalidKeyMaterial, KeyUnavailable, KeyExhausted, KeyNotFound, PolicyViolation):
        assert issubclass(err, KeyManagementError)
    assert issubclass(DowngradeBlocked, PolicyViolation)


class _DummyProvider:
    source = KeySource.PQC

    def is_available(self, link_id: str) -> bool:
        return True

    def get_key(self, link_id: str, requester_id: str) -> KeyMaterial:
        return make_key(source=KeySource.PQC, link_id=link_id)

    def get_key_by_id(self, link_id: str, key_id: str, requester_id: str,
                      handshake: bytes | None = None) -> KeyMaterial:
        return make_key(source=KeySource.PQC, link_id=link_id, key_id=key_id)


def test_protocol_is_structural():
    assert isinstance(_DummyProvider(), KeyProvider)
    assert not isinstance(object(), KeyProvider)
