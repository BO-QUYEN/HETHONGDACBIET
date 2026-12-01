from hashlib import sha256
from hmac import compare_digest
from secrets import token_urlsafe

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError


hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
dummy_hash = hasher.hash(token_urlsafe(32))


def verify(password_hash, password):
    try:
        return hasher.verify(password_hash or dummy_hash, password)
    except VerifyMismatchError:
        return False


def digest(token):
    return sha256(token.encode()).digest()


def csrf_valid(cookie, submitted):
    return len(cookie) == 43 and compare_digest(cookie.encode(), submitted.encode())


def strong_password(password, username):
    return 14 <= len(password) <= 128 and len(set(password)) >= 6 and username not in password.casefold()
