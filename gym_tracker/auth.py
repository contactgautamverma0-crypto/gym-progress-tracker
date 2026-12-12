"""Rules for usernames and passwords, password hashing and login throttling.

Nothing here touches Flask or the database, so the rules are easy to test.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Dict, Iterable, Optional

from werkzeug.security import check_password_hash, generate_password_hash

USERNAME_MIN = 3
USERNAME_MAX = 30
PASSWORD_MIN = 8
PASSWORD_MAX = 128

# PBKDF2 with SHA-256 at 600,000 rounds, as OWASP recommends. Unlike scrypt it
# works on every Python build, including the one that comes with macOS.
HASH_METHOD = "pbkdf2:sha256:600000"

# Five wrong passwords for a username within 15 minutes locks it until the
# oldest of them is 15 minutes old.
LOGIN_ATTEMPTS = 5
LOGIN_WINDOW = 15 * 60  # seconds

# Starts with a letter or number, so names like "." or ".." can't upset URLs.
_USERNAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
DEMO_PREFIX = "demo-"  # the demo lifters' usernames start with this

# A few of the most common passwords that pass the length rule.
COMMON_PASSWORDS = frozenset(
    {
        "00000000",
        "11111111",
        "12341234",
        "12345678",
        "123456789",
        "1234567890",
        "123123123",
        "1q2w3e4r",
        "1qaz2wsx",
        "87654321",
        "987654321",
        "abc12345",
        "abcd1234",
        "admin123",
        "baseball",
        "changeme",
        "computer",
        "football",
        "iloveyou",
        "letmein1",
        "liverpool",
        "password",
        "password!",
        "password1",
        "password12",
        "password123",
        "passw0rd",
        "p@ssw0rd",
        "princess",
        "qwerty12",
        "qwerty123",
        "qwertyui",
        "qwertyuiop",
        "starwars",
        "sunshine",
        "superman",
        "trustno1",
        "welcome1",
        "whatever",
        "zaq12wsx",
    }
)


def username_key(username: str) -> str:
    """The form of a username used to find it, so "Sam" and "sam" are the same account."""
    return username.strip().lower()


def check_username(raw: object, errors: Dict[str, str], field: str = "username") -> Optional[str]:
    """The username, trimmed, or None after adding a message to ``errors``."""
    name = str(raw or "").strip()
    if not name:
        errors[field] = "Choose a username."
    elif len(name) < USERNAME_MIN:
        errors[field] = f"Use at least {USERNAME_MIN} characters."
    elif len(name) > USERNAME_MAX:
        errors[field] = f"Use {USERNAME_MAX} characters or fewer."
    elif not _USERNAME.match(name):
        errors[field] = "Use only letters, numbers, dots, dashes and underscores, starting with a letter or number."
    elif name.lower().startswith(DEMO_PREFIX):
        errors[field] = f"Names starting with {DEMO_PREFIX} are kept for the demo lifters. Choose another."
    else:
        return name
    return None


def normalize(password: str) -> str:
    """The same password however the keyboard typed it, as NIST suggests."""
    return unicodedata.normalize("NFKC", password)


def check_new_password(
    password: object,
    confirm: object,
    errors: Dict[str, str],
    *,
    username: Optional[str] = None,
    field: str = "password",
    confirm_field: str = "confirm",
) -> Optional[str]:
    """A new password that follows the rules, or None after adding messages to ``errors``."""
    text = normalize(str(password or ""))
    if not text.strip():
        errors[field] = "Choose a password."
    elif len(text) < PASSWORD_MIN:
        errors[field] = f"Use at least {PASSWORD_MIN} characters."
    elif len(text) > PASSWORD_MAX:
        errors[field] = f"Use {PASSWORD_MAX} characters or fewer."
    elif text.lower() in COMMON_PASSWORDS or len(set(text)) == 1:
        errors[field] = "That password is too easy to guess. Try a few words strung together."
    elif username and text.lower() == username.strip().lower():
        errors[field] = "Don't use your username as your password."
    elif normalize(str(confirm or "")) != text:
        errors[confirm_field] = "The passwords don't match. Type the same password in both boxes."
    else:
        return text
    return None


def hash_password(password: str, method: str = HASH_METHOD) -> str:
    return generate_password_hash(normalize(password), method=method)


def check_password(stored_hash: str, password: str) -> bool:
    """True if ``password`` matches. A hash that can't be read never matches."""
    try:
        return check_password_hash(stored_hash, normalize(password))
    except (ValueError, TypeError, AttributeError):
        return False


def needs_rehash(stored_hash: str, method: str = HASH_METHOD) -> bool:
    """True if the hash was made with different settings, so it should be made again."""
    return not stored_hash.startswith(method + "$")


def lockout_remaining(
    failures: Iterable[float], now: float, limit: int = LOGIN_ATTEMPTS, window: float = LOGIN_WINDOW
) -> float:
    """Seconds until a locked username can try again, or 0 if it isn't locked.

    ``failures`` are the times of wrong passwords, in seconds.
    """
    recent = sorted(at for at in failures if now - window < at <= now)
    if len(recent) < limit:
        return 0.0
    # Unlocked once all but limit - 1 of the recent failures are older than the window.
    return max(0.0, recent[len(recent) - limit] + window - now)


def wait_text(seconds: float) -> str:
    """How long to wait, rounded up to whole minutes: "1 minute", "15 minutes"."""
    minutes = max(1, math.ceil(seconds / 60))
    return f"{minutes} minute" if minutes == 1 else f"{minutes} minutes"
