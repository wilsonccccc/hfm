"""Account management: OAuth device flow, token storage and refresh."""

import time
import webbrowser

import requests

from . import config

DEVICE_ENDPOINT = "https://huggingface.co/oauth/device"
TOKEN_ENDPOINT = "https://huggingface.co/oauth/token"


class AuthError(RuntimeError):
    pass


def _token_request(data: dict) -> dict:
    resp = requests.post(TOKEN_ENDPOINT, data=data, timeout=30)
    try:
        payload = resp.json()
    except ValueError:
        raise AuthError(f"Token endpoint returned non-JSON (HTTP {resp.status_code})")
    if resp.status_code != 200:
        raise AuthError(f"Token endpoint error: {payload}")
    return payload


def device_flow_login(client_id: str, scopes: str) -> dict:
    """Run the OAuth device-code flow and return the full token payload."""
    resp = requests.post(
        DEVICE_ENDPOINT, data={"client_id": client_id, "scope": scopes}, timeout=30
    )
    if resp.status_code != 200:
        raise AuthError(f"Device flow failed: {resp.text}")
    dev = resp.json()

    print(f"\nOpen this URL to authorize hfm: {dev['verification_uri']}")
    print(f"Enter code: {dev['user_code']}\n")
    try:
        webbrowser.open(dev.get("verification_uri_complete", dev["verification_uri"]))
    except Exception:
        pass

    interval = dev.get("interval", 5)
    deadline = time.time() + dev.get("expires_in", 600)
    while time.time() < deadline:
        time.sleep(interval)
        payload = _token_request(
            {
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "device_code": dev["device_code"],
                "client_id": client_id,
            }
        )
        if "access_token" in payload:
            return payload
        if payload.get("error") == "authorization_pending":
            continue
        if payload.get("error") == "slow_down":
            interval += 5
            continue
        raise AuthError(f"Authorization failed: {payload.get('error')}")
    raise AuthError("Device code expired before authorization completed")


def refresh_token(account: str) -> dict:
    """Refresh an expired access token for an account; returns new payload."""
    tokens = config.load_tokens()
    payload = tokens[account]
    client_id = config.load_config()["oauth_client_id"]
    new = _token_request(
        {
            "grant_type": "refresh_token",
            "refresh_token": payload["refresh_token"],
            "client_id": client_id,
        }
    )
    new.setdefault("refresh_token", payload["refresh_token"])
    new["expires_at"] = time.time() + new.get("expires_in", 0)
    tokens[account] = new
    config.save_tokens(tokens)
    return new


def store_account(name: str, payload: dict) -> None:
    payload = dict(payload)
    payload["expires_at"] = time.time() + payload.get("expires_in", 0)
    tokens = config.load_tokens()
    tokens[name] = payload
    config.save_tokens(tokens)


def list_accounts() -> list[str]:
    return sorted(config.load_tokens())


def remove_account(name: str) -> bool:
    tokens = config.load_tokens()
    if name not in tokens:
        return False
    del tokens[name]
    config.save_tokens(tokens)
    cfg = config.load_config()
    if cfg.get("default_account") == name:
        cfg["default_account"] = next(iter(tokens), None)
        config.save_config(cfg)
    return True


def resolve_account(name: str | None) -> str:
    tokens = config.load_tokens()
    if name:
        if name not in tokens:
            raise AuthError(f"Unknown account '{name}'. Known: {', '.join(sorted(tokens))}")
        return name
    default = config.load_config().get("default_account")
    if default and default in tokens:
        return default
    if len(tokens) == 1:
        return next(iter(tokens))
    raise AuthError("Multiple accounts configured; pass --account or set a default with `hfm account default`")


def get_client(name: str | None) -> tuple[str, "HFClient"]:
    """Resolve an account name and return (account, HFClient) with a valid token."""
    from .hf_client import HFClient

    account = resolve_account(name)
    tokens = config.load_tokens()
    payload = tokens[account]
    if time.time() >= payload.get("expires_at", 0) - 60 and payload.get("refresh_token"):
        payload = refresh_token(account)
    return account, HFClient(token=payload["access_token"])
