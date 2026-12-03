"""Local OAuth and read-only connection check for Google's Calendar MCP server."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from secrets import token_urlsafe
from threading import RLock
from typing import Any
from urllib.parse import urlencode

import httpx
import keyring


# This client is called only after the user starts calendar creation in the app
# and does not implement MCP form elicitation, so use Google's self-mode endpoint.
MCP_URL = "https://calendarmcp.googleapis.com/mcp/v1self"
REDIRECT_URI = os.getenv(
    "GOOGLE_CALENDAR_MCP_REDIRECT_URI",
    "http://127.0.0.1:8000/calendar/oauth/callback",
)
SCOPES = (
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/calendar.events.freebusy",
    "https://www.googleapis.com/auth/calendar.events.readonly",
    "https://www.googleapis.com/auth/calendar.events",
)
KEYRING_SERVICE = "ai-career-guide-google-calendar-mcp"
KEYRING_USER = "default"
OAUTH_STATE_TTL = timedelta(minutes=10)

_state_lock = RLock()
_pending_states: dict[str, datetime] = {}


class CalendarMCPError(RuntimeError):
    """A safe-to-log connection or authorization failure."""


class CalendarMCPUnknownOutcome(CalendarMCPError):
    """The server may have completed a write before the connection failed."""


def _credentials() -> tuple[str, str]:
    client_id = os.getenv("GOOGLE_CALENDAR_MCP_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CALENDAR_MCP_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise CalendarMCPError(
            "Set GOOGLE_CALENDAR_MCP_CLIENT_ID and "
            "GOOGLE_CALENDAR_MCP_CLIENT_SECRET in the local .env file."
        )
    return client_id, client_secret


def begin_oauth() -> str:
    client_id, _ = _credentials()
    state = token_urlsafe(32)
    now = datetime.now(timezone.utc)
    with _state_lock:
        expired = [key for key, expiry in _pending_states.items() if expiry <= now]
        for key in expired:
            _pending_states.pop(key, None)
        _pending_states[state] = now + OAUTH_STATE_TTL
    params = {
        "client_id": client_id,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


def _consume_state(state: str) -> bool:
    now = datetime.now(timezone.utc)
    with _state_lock:
        expires = _pending_states.pop(state, None)
    return expires is not None and expires > now


def finish_oauth(code: str, state: str) -> None:
    if not _consume_state(state):
        raise CalendarMCPError("OAuth state is invalid, expired, or already used. Start connection again.")
    client_id, client_secret = _credentials()
    try:
        response = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": REDIRECT_URI,
                "grant_type": "authorization_code",
            },
            timeout=20.0,
        )
        response.raise_for_status()
        token_data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise CalendarMCPError("Google OAuth token exchange failed. Check client settings and try again.") from exc

    refresh_token = token_data.get("refresh_token")
    if not refresh_token:
        raise CalendarMCPError(
            "Google did not return a refresh token. Revoke this app in your Google Account and connect again."
        )
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_USER, refresh_token)
    except Exception as exc:
        raise CalendarMCPError("Could not store the refresh token in Windows Credential Manager.") from exc


def _access_token() -> str:
    refresh_token = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
    if not refresh_token:
        raise CalendarMCPError("Google Calendar is not connected. Open /calendar/oauth/start first.")
    client_id, client_secret = _credentials()
    try:
        response = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=20.0,
        )
        response.raise_for_status()
        access_token = response.json().get("access_token")
    except (httpx.HTTPError, ValueError) as exc:
        raise CalendarMCPError("Google rejected the saved authorization. Reconnect the account.") from exc
    if not access_token:
        raise CalendarMCPError("Google did not return an access token. Reconnect the account.")
    return access_token


def _rpc(
    client: httpx.Client,
    method: str,
    request_id: int | None,
    params: dict[str, Any] | None = None,
    session_id: str | None = None,
    protocol_version: str | None = None,
    unknown_on_transport_error: bool = False,
) -> tuple[dict[str, Any] | None, httpx.Headers]:
    access_token = _access_token()
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    if protocol_version:
        headers["MCP-Protocol-Version"] = protocol_version
    body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
    if request_id is not None:
        body["id"] = request_id
    if params is not None:
        body["params"] = params
    try:
        response = client.post(MCP_URL, headers=headers, json=body)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if unknown_on_transport_error and exc.response.status_code >= 500:
            raise CalendarMCPUnknownOutcome(
                "Google Calendar did not confirm whether it created the event. Check Calendar before retrying."
            ) from exc
        raise CalendarMCPError(
            f"Google Calendar MCP returned HTTP {exc.response.status_code}. Check OAuth access and enabled APIs."
        ) from exc
    except httpx.HTTPError as exc:
        if unknown_on_transport_error:
            raise CalendarMCPUnknownOutcome(
                "The connection ended before Google Calendar confirmed whether it created the event. Check Calendar before retrying."
            ) from exc
        raise CalendarMCPError("Could not reach the Google Calendar MCP server.") from exc

    if response.status_code == 202 or not response.content:
        return None, response.headers
    content_type = response.headers.get("content-type", "")
    try:
        if "text/event-stream" in content_type:
            payloads = [
                line[5:].strip()
                for line in response.text.splitlines()
                if line.startswith("data:") and line[5:].strip() not in ("", "[DONE]")
            ]
            if not payloads:
                raise CalendarMCPError("Google Calendar MCP returned an empty event stream.")
            result = json.loads(payloads[-1])
        else:
            result = response.json()
    except (ValueError, json.JSONDecodeError) as exc:
        raise CalendarMCPError("Google Calendar MCP returned an unreadable response.") from exc
    if "error" in result:
        error = result["error"]
        raise CalendarMCPError(f"Google Calendar MCP error: {error.get('message', 'request failed')}")
    return result, response.headers


def _initialize(client: httpx.Client) -> tuple[str | None, str]:
    initialized, headers = _rpc(
        client,
        "initialize",
        1,
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "ai-career-guide", "version": "0.1.0"},
        },
    )
    if initialized is None:
        raise CalendarMCPError("Google Calendar MCP did not complete protocol initialization.")
    session_id = headers.get("Mcp-Session-Id")
    protocol_version = initialized.get("result", {}).get("protocolVersion", "2025-03-26")
    _rpc(
        client,
        "notifications/initialized",
        None,
        session_id=session_id,
        protocol_version=protocol_version,
    )
    return session_id, protocol_version


def list_tools() -> list[dict[str, Any]]:
    """Initialize an MCP session and list available tools without calling them."""
    with httpx.Client(timeout=30.0) as client:
        session_id, protocol_version = _initialize(client)
        result, _ = _rpc(
            client,
            "tools/list",
            2,
            params={},
            session_id=session_id,
            protocol_version=protocol_version,
        )
    if result is None:
        raise CalendarMCPError("Google Calendar MCP returned no tool list.")
    return result.get("result", {}).get("tools", [])


def create_calendar_event(arguments: dict[str, Any]) -> dict[str, Any]:
    """Call only Google's create_event MCP tool with backend-validated arguments."""
    with httpx.Client(timeout=30.0) as client:
        session_id, protocol_version = _initialize(client)
        available = _rpc(
            client,
            "tools/list",
            2,
            params={},
            session_id=session_id,
            protocol_version=protocol_version,
        )[0]
        tools = available.get("result", {}).get("tools", []) if available else []
        if not any(tool.get("name") == "create_event" for tool in tools):
            raise CalendarMCPError("Google Calendar MCP does not expose the create_event tool.")
        response, _ = _rpc(
            client,
            "tools/call",
            3,
            params={"name": "create_event", "arguments": arguments},
            session_id=session_id,
            protocol_version=protocol_version,
            unknown_on_transport_error=True,
        )
    if response is None:
        raise CalendarMCPUnknownOutcome(
            "Google Calendar did not return the event result. Check Calendar before retrying."
        )
    result = response.get("result", {})
    if result.get("isError"):
        contents = result.get("content", [])
        message = next((item.get("text") for item in contents if item.get("text")), "Event creation failed.")
        raise CalendarMCPError(message[:500])
    return result
