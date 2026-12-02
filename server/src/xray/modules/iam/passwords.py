"""Password hashing with Argon2id (argon2-cffi defaults, RFC 9106 low-memory profile) and a minimal policy."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()

# A hash of a random value, verified when the username does not exist so timing does not reveal valid usernames.
_DUMMY_HASH = _hasher.hash("xray-timing-equaliser-not-a-password")

MIN_LENGTH = 12


class WeakPassword(ValueError):
    pass


def check_policy(password: str, username: str) -> None:
    if len(password) < MIN_LENGTH:
        raise WeakPassword(f"Parol kamida {MIN_LENGTH} belgidan iborat bo‘lishi kerak.")
    if username and username.lower() in password.lower():
        raise WeakPassword("Parolda foydalanuvchi nomi bo‘lmasligi kerak.")
    if len(set(password)) < 6:
        raise WeakPassword("Parol juda bir xil belgilardan iborat.")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        if password_hash is None:
            _hasher.verify(_DUMMY_HASH, password)
            return False
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)
