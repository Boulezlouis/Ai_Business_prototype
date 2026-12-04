"""
Beveiliging van de HTTP-kant (dashboard + API), als één ASGI-middleware.

Volgorde per verzoek:
  1. /api/health is altijd bereikbaar (voor monitoring), zonder login, en lekt niets.
  2. /docs, /redoc en /openapi.json geven 404 als docs uit staan (standaard in productie).
  3. Login (HTTP Basic) als GRAMIQ_DASHBOARD_GEBRUIKER/-WACHTWOORD ingesteld zijn.
     Vergelijken in constante tijd (secrets.compare_digest) tegen timing-aanvallen.
     Mislukte pogingen tellen mee voor de rate limit: brute force wordt na een minuut
     vanzelf afgeremd.
  4. Rate limit per IP-adres (sliding window van 60 s); 429 bij overschrijden.
  5. Beveiligingsheaders op elk antwoord: CSP zonder externe bronnen, geen framing,
     geen MIME-sniffing, geen referrer, geen camera/micro/locatie.

Werkt achter een reverse proxy (Caddy) als uvicorn met --proxy-headers draait,
zodat request.client het echte IP-adres van de gebruiker is.
"""
from __future__ import annotations

import base64
import binascii
import logging
import secrets
import threading
import time
from collections import defaultdict, deque

log = logging.getLogger("gramiq.beveiliging")

OPEN_PADEN = {"/api/health"}
DOCS_PADEN = {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}

# Het dashboard gebruikt enkel eigen scripts en stijlen (inline style-attributen van React
# vragen 'unsafe-inline' voor style-src; scripts blijven strikt 'self').
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
       "form-action 'self'")
# /docs (Swagger UI) laadt zijn scripts van een CDN; enkel daar een ruimere CSP.
CSP_DOCS = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
            "frame-ancestors 'none'")

HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    (b"cross-origin-opener-policy", b"same-origin"),
]


class RateLimiter:
    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def toegestaan(self, sleutel: str, per_minuut: int) -> bool:
        if per_minuut <= 0:
            return True
        nu = time.monotonic()
        with self._lock:
            q = self._hits[sleutel]
            while q and q[0] < nu - 60:
                q.popleft()
            if len(q) >= per_minuut:
                return False
            q.append(nu)
            if len(self._hits) > 10000:      # geheugen begrenzen bij veel verschillende IP's
                for k in [k for k, v in self._hits.items() if not v or v[-1] < nu - 60]:
                    del self._hits[k]
            return True


def _basic_ok(header: bytes | None, gebruiker: str, wachtwoord: str) -> bool:
    if not header or not header.lower().startswith(b"basic "):
        return False
    try:
        gu, _, gw = base64.b64decode(header[6:].strip(), validate=True).decode("utf-8").partition(":")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return False
    # beide vergelijkingen altijd uitvoeren (geen vroege return = geen timing-lek op de gebruikersnaam)
    ok_u = secrets.compare_digest(gu.encode(), gebruiker.encode())
    ok_w = secrets.compare_digest(gw.encode(), wachtwoord.encode())
    return ok_u and ok_w


class BeveiligingsMiddleware:
    """ASGI-middleware. `inst` = config.Instellingen (wordt per verzoek gelezen, dus testbaar)."""

    def __init__(self, app, inst):
        self.app = app
        self.inst = inst
        self.limiter = RateLimiter()
        self.mislukte_logins = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        pad = scope.get("path", "")
        headers = dict(scope.get("headers") or [])
        ip = (scope.get("client") or ("?", 0))[0]
        is_docs = pad in DOCS_PADEN

        async def stuur_met_headers(bericht):
            if bericht["type"] == "http.response.start":
                h = list(bericht.get("headers", []))
                h += HEADERS
                h.append((b"content-security-policy", (CSP_DOCS if is_docs else CSP).encode()))
                if pad.startswith("/api/"):
                    h.append((b"cache-control", b"no-store"))
                bericht = dict(bericht, headers=h)
            await send(bericht)

        if pad in OPEN_PADEN:
            return await self.app(scope, receive, stuur_met_headers)

        if is_docs and not self.inst.docs:
            return await _antwoord(stuur_met_headers, 404, b'{"detail":"Not Found"}')

        if not self.limiter.toegestaan(ip, self.inst.rate_limit_per_min):
            log.warning("Rate limit overschreden door %s op %s", ip, pad)
            return await _antwoord(stuur_met_headers, 429, b'{"detail":"Te veel verzoeken, probeer zo opnieuw"}',
                                   [(b"retry-after", b"60")])

        if self.inst.login_aan and not _basic_ok(headers.get(b"authorization"),
                                                 self.inst.dashboard_gebruiker, self.inst.dashboard_wachtwoord):
            if headers.get(b"authorization"):
                self.mislukte_logins += 1
                log.warning("Mislukte login vanaf %s op %s", ip, pad)
            return await _antwoord(stuur_met_headers, 401, b'{"detail":"Login vereist"}',
                                   [(b"www-authenticate", b'Basic realm="GramIQ", charset="UTF-8"')])

        return await self.app(scope, receive, stuur_met_headers)


async def _antwoord(send, status: int, body: bytes, extra=None):
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
                + (extra or [])})
    await send({"type": "http.response.body", "body": body})
