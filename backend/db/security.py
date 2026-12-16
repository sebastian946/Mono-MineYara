"""Password hashing. Passwords are never stored or compared in plain text."""

from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()  # Argon2


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _password_hash.verify(password, password_hash)


# A real hash of a random password, checked when the email of a login does not exist so the
# response takes as long as a wrong password.
DUMMY_HASH = _password_hash.hash("dummy-password-that-never-matches")
