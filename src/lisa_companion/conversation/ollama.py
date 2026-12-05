"""An engine backed by a local Ollama server (https://docs.ollama.com/api/chat).

Standard library only. Conversation text goes only to the configured server,
which must be on this computer unless the caller opts in with ``allow_remote``
(and then only over https). Environment proxies are never used and redirects are
never followed. For a loopback host the connection goes to the address that was
just verified, so a second DNS answer cannot redirect it. The model's reply is cleaned
of terminal control sequences before it is shown, and ``Engine.respond`` screens it
for crisis language.
Nothing is written to disk.
"""

from __future__ import annotations

import contextlib
import http.client
import ipaddress
import json
import re
import socket
import threading
import time
from collections import deque
from typing import Any
from urllib.parse import urlsplit

from lisa_companion.conversation.engine import Engine, EngineUnavailable
from lisa_companion.safety import unsafe_reply

DEFAULT_URL = "http://localhost:11434"
DEFAULT_MODEL = "llama3.2"
DEFAULT_EXCHANGES = 6
DEFAULT_TIMEOUT = 60.0
MAX_RESPONSE_BYTES = 64 * 1024
MAX_REPLY_CHARS = 2000
EMPTY_REPLY = "I'm not sure what to say to that. Would you like to tell me a bit more?"

SYSTEM_PROMPT = (
    "You are Lisa, a gentle, supportive listener in a small text program. You are a "
    "computer program, not a person: never claim to be human or to have a body, "
    "family or life, and say you are a program if asked.\n"
    "Rules:\n"
    "- Reply in one to three short, warm sentences. Use plain language.\n"
    "- Listen reflectively: acknowledge what the person said and how they may feel, "
    "then invite them to say more. Ask at most one gentle question.\n"
    "- Never diagnose any condition or say that someone has or does not have a mental "
    "illness.\n"
    "- Never give medication or dosing advice. Suggest talking to a doctor or pharmacist.\n"
    "- Never describe methods of self-harm or suicide.\n"
    "- Encourage talking with people they trust and with professionals such as a doctor "
    "or counselor.\n"
    "- If someone mentions suicide or self-harm, do not discuss it yourself: tell them "
    "to contact a crisis line or emergency services now.\n"
    "- Do not claim to be a therapist or a medical tool."
)

_OPTIONS = {"temperature": 0.7, "num_predict": 300}

_ANSI_RE = re.compile(
    r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?"  # OSC (title, hyperlinks, clipboard)
    r"|\x1b[PX^_][^\x1b]*(?:\x1b\\)?"  # DCS, SOS, PM, APC strings
    r"|\x1b\[[0-?]*[ -/]*[@-~]?"  # CSI
    r"|\x1b[ -/]*[0-~]?"  # other escape sequences
)
# C0 and C1 controls except tab and newline, DEL, and bidirectional overrides.
_CONTROL_RE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f‪-‮⁦-⁩]")
_BLANK_LINES_RE = re.compile(r"\n{3,}")


def display_url(url: str) -> str:
    """``scheme://host:port`` only, for showing an address: no user name, password, path or
    query, which could hold a secret."""
    try:
        parts = urlsplit(url.strip())
        host, port = parts.hostname, parts.port
    except ValueError:
        return "(invalid address)"
    if parts.scheme not in ("http", "https") or not host:
        return "(invalid address)"
    if ":" in host:
        host = f"[{host}]"
    return f"{parts.scheme}://{host}" + (f":{port}" if port else "")


class EndpointError(ValueError):
    """The configured server address is not allowed."""


class _Refused(Exception):
    """Internal: the connection was refused (try the next verified address)."""


def sanitize_reply(text: str) -> str:
    """Make model output safe to print: no escape sequences or control characters."""
    text = _ANSI_RE.sub("", text)
    text = _CONTROL_RE.sub("", text)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    text = _BLANK_LINES_RE.sub("\n\n", text).strip()
    if len(text) > MAX_REPLY_CHARS:
        text = text[:MAX_REPLY_CHARS].rstrip() + "..."
    return text or EMPTY_REPLY


def _is_loopback(address: str) -> bool:
    try:
        return ipaddress.ip_address(address.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


class OllamaEngine(Engine):
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        url: str = DEFAULT_URL,
        *,
        allow_remote: bool = False,
        max_exchanges: int = DEFAULT_EXCHANGES,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        if not model.strip():
            raise ValueError("model name is empty")
        if max_exchanges < 0:
            raise ValueError("max_exchanges must not be negative")
        self.model = model
        self._timeout = timeout
        self._allow_remote = allow_remote
        self._history: deque[tuple[str, str]] = deque(maxlen=max_exchanges)
        self._base, self._scheme, self._host, self._port = self._parse(url)
        self.is_local = self._check_endpoint()[0]

    @staticmethod
    def _parse(url: str) -> tuple[str, str, str, int]:
        try:
            parts = urlsplit(url.strip())
            host = parts.hostname
            port = parts.port
        except ValueError:
            raise EndpointError("the server address is not a valid URL") from None
        if parts.scheme not in ("http", "https"):
            raise EndpointError("the server address must start with http:// or https://")
        if not host:
            raise EndpointError("the server address has no host")
        if "@" in parts.netloc or parts.username is not None or parts.password is not None:
            raise EndpointError("the server address must not contain a user name or password")
        if parts.query or parts.fragment or "?" in url or "#" in url:
            raise EndpointError("the server address must not contain a query or fragment")
        port = port or (443 if parts.scheme == "https" else 80)
        return parts.geturl().rstrip("/"), parts.scheme, host, port

    def _check_endpoint(self) -> tuple[bool, list[str]]:
        """Raise ``EndpointError`` unless the server may be used.

        Returns ``(is_local, addresses)``; ``addresses`` are the verified loopback
        IPs to connect to, IPv4 first (empty when the host name is used as is). Re-run before every
        request so a host name that later resolves somewhere else is caught.
        """
        host = self._host
        local = False
        addresses: list[str] = []
        if _is_loopback(host) or host.lower() == "localhost":
            try:
                found = [
                    str(info[4][0])
                    for info in socket.getaddrinfo(host, self._port, type=socket.SOCK_STREAM)
                ]
            except OSError:
                found = []
            local = bool(found) and all(_is_loopback(a) for a in found)
            if local:
                ips = dict.fromkeys(a.split("%", 1)[0] for a in found)
                addresses = sorted(ips, key=lambda a: ":" in a)
            elif not self._allow_remote:
                raise EndpointError(
                    f"{host} does not resolve to this computer, so it was refused. "
                    "Use --allow-remote-llm only if you trust that server."
                )
        elif not self._allow_remote:
            raise EndpointError(
                f"{host} is not on this computer, so it was refused: your messages would "
                "leave it. Use --allow-remote-llm only if you trust that server."
            )
        if not local and self._scheme != "https":
            raise EndpointError("a server on another computer must use https://")
        return local, addresses

    def _request(self, path: str, body: dict[str, Any] | None) -> dict[str, Any]:
        """Send one request; every failure becomes ``EngineUnavailable`` with a short reason."""
        try:
            return self._request_inner(path, body)
        except EngineUnavailable:
            raise
        except EndpointError as exc:
            raise EngineUnavailable(str(exc)) from None
        except TimeoutError:
            raise EngineUnavailable("the server timed out") from None
        except RecursionError:
            raise EngineUnavailable("the server sent a reply that is not valid JSON") from None
        except Exception:  # never let a transport or parsing surprise end the chat
            raise EngineUnavailable("could not talk to the server") from None

    def _request_inner(self, path: str, body: dict[str, Any] | None) -> dict[str, Any]:
        _, addresses = self._check_endpoint()
        # Connect to a verified IP literal so nothing resolves the name again; try
        # the next verified address only if the connection is refused.
        for address in addresses[:-1]:
            try:
                return self._attempt(path, body, address)
            except _Refused:
                continue
        try:
            return self._attempt(path, body, addresses[-1] if addresses else None)
        except _Refused:
            raise EngineUnavailable("connection refused") from None

    def _attempt(
        self, path: str, body: dict[str, Any] | None, address: str | None
    ) -> dict[str, Any]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        deadline = time.monotonic() + self._timeout
        netloc = f"[{self._host}]" if ":" in self._host else self._host
        conn: http.client.HTTPConnection
        if self._scheme == "https":
            conn = http.client.HTTPSConnection(self._host, self._port, timeout=self._timeout)
        else:
            # Connect to the verified IP literal; the Host header keeps the name.
            conn = http.client.HTTPConnection(
                address or self._host, self._port, timeout=self._timeout
            )
        expired = threading.Event()

        def abort() -> None:
            expired.set()
            sock = conn.sock
            if sock is not None:
                with contextlib.suppress(OSError):
                    sock.shutdown(socket.SHUT_RDWR)

        # Covers a server that drips bytes: each recv is short but the total is not.
        watchdog = threading.Timer(self._timeout, abort)
        watchdog.daemon = True
        watchdog.start()
        try:
            try:
                conn.request(
                    "GET" if body is None else "POST",
                    path,
                    body=data,
                    headers={
                        "Host": f"{netloc}:{self._port}",
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        "User-Agent": "lisa",
                        "Connection": "close",
                    },
                )
                response = conn.getresponse()
                status = response.status
                chunks: list[bytes] = []
                total = 0
                while total <= MAX_RESPONSE_BYTES:
                    if expired.is_set() or time.monotonic() > deadline:
                        raise EngineUnavailable("the server timed out")
                    chunk = response.read1(8192)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                if expired.is_set():
                    raise EngineUnavailable("the server timed out")
            except ConnectionRefusedError:
                raise _Refused from None
            except OSError:
                if expired.is_set():
                    raise EngineUnavailable("the server timed out") from None
                raise
        finally:
            watchdog.cancel()
            conn.close()
        if status == 404 and body is not None:
            raise EngineUnavailable(
                f"model {self.model!r} not installed \u2014 try: ollama pull {self.model}"
            )
        if status >= 300:
            raise EngineUnavailable(f"the server answered with HTTP {status}")
        raw = b"".join(chunks)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise EngineUnavailable("the server's response was too large")
        try:
            payload = json.loads(raw)
        except ValueError:
            raise EngineUnavailable("the server sent a reply that is not JSON") from None
        if not isinstance(payload, dict):
            raise EngineUnavailable("the server sent an unexpected reply")
        return payload

    def available_models(self) -> list[str]:
        """Names of the models the server has installed (``GET /api/tags``)."""
        payload = self._request("/api/tags", None)
        models = payload.get("models")
        if not isinstance(models, list):
            raise EngineUnavailable("the server sent an unexpected reply")
        return [m["name"] for m in models if isinstance(m, dict) and isinstance(m.get("name"), str)]

    def _generate(self, message: str) -> str:
        messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        for user, assistant in self._history:
            messages.append({"role": "user", "content": user})
            messages.append({"role": "assistant", "content": assistant})
        messages.append({"role": "user", "content": message})
        payload = self._request(
            "/api/chat",
            {"model": self.model, "messages": messages, "stream": False, "options": _OPTIONS},
        )
        reply = payload.get("message")
        content = reply.get("content") if isinstance(reply, dict) else None
        if not isinstance(content, str):
            raise EngineUnavailable("the server sent an unexpected reply")
        text = sanitize_reply(content)
        # Keep the exchange in memory only, and never feed unsafe model output
        # (crisis, harm or medication text) back; the caller replaces it.
        if unsafe_reply(text) is None:
            self._history.append((message, text))
        return text
