"""Signing in with Google, using OpenID Connect's authorization code flow.

1. ``start`` sends the browser to Google with a random state, a nonce and a
   PKCE challenge. The app keeps them in its signed session cookie.
2. Google sends the browser back with a one-time code and the same state.
3. ``finish`` checks the state, then swaps the code for an ID token directly
   with Google over HTTPS, sending the client secret and the PKCE verifier.

Google's OpenID Connect guide says an ID token received this way, straight
from its token endpoint, can be trusted without checking its signature. Its
claims are still checked, so a token meant for another app, an expired one or
one from a different sign-in attempt is refused. People are recognised by the
token's ``sub``, which never changes, not by their email address, which can.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple
from urllib.parse import urlencode, urlsplit

import requests

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
SCOPE = "openid email profile"
CALLBACK_PATH = "/login/google/callback"

SETTINGS_FILE = "google.json"
CLIENT_ID_SUFFIX = ".apps.googleusercontent.com"
FLOW_LIFETIME = 10 * 60  # seconds someone has to choose their account at Google
CLOCK_LEEWAY = 60  # seconds, for small differences between our clock and Google's
TIMEOUT = 10  # seconds to wait for Google's token endpoint
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


class SettingsError(ValueError):
    """The Google settings are missing a value or have a wrong one."""


class SignInError(Exception):
    """A sign-in that can't go ahead. The message is written for the person signing in."""


@dataclass(frozen=True)
class Settings:
    client_id: str
    client_secret: str
    # The site's address, like https://you.pythonanywhere.com. Without it, Google
    # sends people back to whatever address their browser used.
    public_url: Optional[str] = None

    def redirect_uri(self, host_url: str) -> str:
        """Where Google sends people back to. ``host_url`` is the address the browser used."""
        return (self.public_url or host_url.rstrip("/")) + CALLBACK_PATH


@dataclass(frozen=True)
class Identity:
    """Who Google says signed in."""

    sub: str  # Google's id for the account; it never changes
    email: str
    name: str = ""  # their first name if Google shares it, for suggesting a username


# ---------- Settings ----------


def check_client_id(value: str) -> Optional[str]:
    """An error message if ``value`` doesn't look like a Google web client ID."""
    if not value:
        return "Enter the client ID."
    if not value.endswith(CLIENT_ID_SUFFIX) or len(value) > 200 or any(c.isspace() for c in value):
        return f"A client ID ends in {CLIENT_ID_SUFFIX}. Copy it from the Clients page in Google Cloud."
    return None


def check_client_secret(value: str) -> Optional[str]:
    if not value:
        return "Enter the client secret."
    if len(value) > 200 or any(c.isspace() for c in value):
        return "That doesn't look like a client secret. Copy it again from Google Cloud."
    return None


def normalize_public_url(value: str) -> Tuple[Optional[str], Optional[str]]:
    """(the site's address without a trailing slash, or an error message).

    It must be just a scheme and a host, like https://you.pythonanywhere.com.
    Plain http is only allowed for this computer, which Google allows too.
    """
    value = value.strip().rstrip("/")
    if not value:
        return None, None
    try:
        parts = urlsplit(value)
        port = parts.port  # raises for a port that isn't a number
    except ValueError:
        return None, "That isn't a web address. It should look like https://you.pythonanywhere.com"
    host = parts.hostname or ""
    if parts.scheme not in ("https", "http") or not host or parts.path or parts.query or parts.fragment:
        return None, "Give just the address, like https://you.pythonanywhere.com, with nothing after it."
    if parts.username or parts.password:
        return None, "The address can't contain a username or password."
    if parts.scheme == "http" and host not in LOOPBACK_HOSTS:
        return None, "Online, the address must start with https://"
    netloc = f"[{host}]" if ":" in host else host
    if port is not None:
        netloc += f":{port}"
    return f"{parts.scheme}://{netloc.lower()}", None


def _clean(raw: Mapping[str, Any], source: str) -> Settings:
    client_id = str(raw.get("client_id") or "").strip()
    client_secret = str(raw.get("client_secret") or "").strip()
    problem = check_client_id(client_id) or check_client_secret(client_secret)
    public_url, url_problem = normalize_public_url(str(raw.get("public_url") or ""))
    problem = problem or url_problem
    if problem:
        raise SettingsError(f"{source}: {problem} Run: python -m gym_tracker --setup-google")
    return Settings(client_id, client_secret, public_url)


def load_settings(instance_path: str, environ: Optional[Mapping[str, str]] = None) -> Optional[Settings]:
    """The Google settings, or None if Google sign-in hasn't been set up.

    Environment variables GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and
    GYM_PUBLIC_URL win. Otherwise they come from instance/google.json, which
    ``python -m gym_tracker --setup-google`` writes.
    """
    environ = os.environ if environ is None else environ
    if environ.get("GOOGLE_CLIENT_ID") or environ.get("GOOGLE_CLIENT_SECRET"):
        raw = {
            "client_id": environ.get("GOOGLE_CLIENT_ID"),
            "client_secret": environ.get("GOOGLE_CLIENT_SECRET"),
            "public_url": environ.get("GYM_PUBLIC_URL"),
        }
        return _clean(raw, "The GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables")
    path = Path(instance_path) / SETTINGS_FILE
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SettingsError(f"Couldn't read {path}: {error}. Run: python -m gym_tracker --setup-google") from error
    if not isinstance(raw, dict):
        raise SettingsError(f"{path} should hold a JSON object. Run: python -m gym_tracker --setup-google")
    if environ.get("GYM_PUBLIC_URL"):
        raw = dict(raw, public_url=environ["GYM_PUBLIC_URL"])
    return _clean(raw, str(path))


def save_settings(instance_path: str, settings: Settings) -> Path:
    """Write instance/google.json, readable only by you where the file system allows it."""
    path = Path(instance_path) / SETTINGS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"client_id": settings.client_id, "client_secret": settings.client_secret}
    if settings.public_url:
        data["public_url"] = settings.public_url
    # Created with owner-only permissions, so the secret is never readable by others, even briefly.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
        file.write("\n")
    with contextlib.suppress(OSError):  # not every file system supports permissions
        path.chmod(0o600)  # in case the file already existed with wider permissions
    return path


# ---------- The sign-in ----------


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def pkce_challenge(verifier: str) -> str:
    return _b64url(hashlib.sha256(verifier.encode("ascii")).digest())


def start(settings: Settings, redirect_uri: str, now: float, auth_url: str = AUTH_URL) -> Tuple[str, Dict[str, Any]]:
    """(the address to send the browser to, what to remember until it comes back)."""
    flow = {
        "state": secrets.token_urlsafe(32),
        "nonce": secrets.token_urlsafe(32),
        "verifier": secrets.token_urlsafe(64),  # 86 characters; PKCE allows 43 to 128
        "at": now,
    }
    params = {
        "client_id": settings.client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "state": flow["state"],
        "nonce": flow["nonce"],
        "code_challenge": pkce_challenge(flow["verifier"]),
        "code_challenge_method": "S256",
        "prompt": "select_account",  # lets people pick which Google account, handy on shared computers
    }
    return f"{auth_url}?{urlencode(params)}", flow


def post_token(url: str, data: Mapping[str, str]) -> Dict[str, Any]:
    """Swap the code for tokens at Google's token endpoint. Tests replace this."""
    try:
        response = requests.post(url, data=dict(data), headers={"Accept": "application/json"}, timeout=TIMEOUT)
    except requests.RequestException as error:
        raise SignInError("Couldn't reach Google to finish signing in. Try again in a moment.") from error
    if response.status_code != 200:
        raise SignInError("Google didn't accept that sign-in. Try again.")
    try:
        body = response.json()
    except ValueError as error:
        raise SignInError("Google sent back something unexpected. Try again.") from error
    if not isinstance(body, dict):
        raise SignInError("Google sent back something unexpected. Try again.")
    return body


def decode_claims(id_token: object) -> Dict[str, Any]:
    """The claims in an ID token's middle part. Its signature isn't checked: see the module docstring."""
    if not isinstance(id_token, str) or id_token.count(".") != 2 or len(id_token) > 16_000:
        raise SignInError("Google sent back something unexpected. Try again.")
    payload = id_token.split(".")[1]
    try:
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (ValueError, UnicodeDecodeError) as error:
        raise SignInError("Google sent back something unexpected. Try again.") from error
    if not isinstance(claims, dict):
        raise SignInError("Google sent back something unexpected. Try again.")
    return claims


def check_claims(claims: Mapping[str, Any], settings: Settings, nonce: str, now: float) -> Identity:
    """Turn checked claims into an Identity, or raise SignInError."""
    unexpected = SignInError("That sign-in couldn't be checked. Try again.")
    if claims.get("iss") not in ISSUERS:
        raise unexpected
    audience = claims.get("aud")
    # A list of audiences is allowed only if the token was issued to this app.
    client_id = settings.client_id
    issued_to_us = isinstance(audience, list) and client_id in audience and claims.get("azp") == client_id
    if audience != client_id and not issued_to_us:
        raise unexpected
    expires = claims.get("exp")
    if not isinstance(expires, (int, float)) or isinstance(expires, bool) or expires + CLOCK_LEEWAY < now:
        raise unexpected
    sent_nonce = claims.get("nonce")
    if not isinstance(sent_nonce, str) or not hmac.compare_digest(sent_nonce.encode(), nonce.encode()):
        raise unexpected
    sub = claims.get("sub")
    email = claims.get("email")
    if not isinstance(sub, str) or not sub or len(sub) > 255:
        raise unexpected
    if not isinstance(email, str) or "@" not in email or len(email) > 320:
        raise SignInError("Google didn't share an email address for that account, so it can't be used here.")
    if claims.get("email_verified") not in (True, "true"):
        raise SignInError(
            "That Google account's email address isn't verified yet. Verify it with Google, then try again."
        )
    name = claims.get("given_name") or claims.get("name") or ""
    name = name.strip()[:60] if isinstance(name, str) else ""
    return Identity(sub=sub, email=email.strip(), name=name)


def finish(
    settings: Settings,
    flow: Optional[Mapping[str, Any]],
    args: Mapping[str, str],
    redirect_uri: str,
    now: float,
    token_url: str = TOKEN_URL,
) -> Identity:
    """Check what Google sent back to the callback and find out who signed in."""
    if args.get("error"):
        if args.get("error") == "access_denied":
            raise SignInError("Signing in with Google was cancelled.")
        raise SignInError("Google couldn't sign you in. Try again.")
    expired = SignInError("That sign-in took too long or was already used. Try again.")
    state = args.get("state") or ""
    if (
        not isinstance(flow, Mapping)
        or not isinstance(flow.get("state"), str)
        or not hmac.compare_digest(state.encode(), flow["state"].encode())
    ):
        raise expired
    started = flow.get("at")
    if not isinstance(started, (int, float)) or not 0 <= now - started <= FLOW_LIFETIME:
        raise expired
    code = args.get("code")
    if not code or len(code) > 2048:
        raise SignInError("Google didn't send a sign-in code. Try again.")
    tokens = post_token(
        token_url,
        {
            "code": code,
            "client_id": settings.client_id,
            "client_secret": settings.client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": str(flow.get("verifier", "")),
        },
    )
    claims = decode_claims(tokens.get("id_token"))
    return check_claims(claims, settings, str(flow.get("nonce", "")), now)
