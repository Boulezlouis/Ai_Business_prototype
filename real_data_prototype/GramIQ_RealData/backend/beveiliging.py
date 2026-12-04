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
  5. Schrijfverzoeken (POST/PUT/...) enkel als JSON (415), hoogstens 8 KB (413) en enkel
     vanaf het dashboard zelf (403 bij een vreemde Origin of Sec-Fetch-Site): bescherming tegen
     CSRF, want de browser stuurt de Basic-login automatisch mee, ook vanaf een andere website.
  6. Beveiligingsheaders op elk antwoord: CSP zonder externe bronnen, geen framing,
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


SCHRIJF_METHODES = {"POST", "PUT", "PATCH", "DELETE"}
MAX_BODY_BYTES = 8 * 1024
BEHEER_MAX_FOUTEN = 10          # per IP per minuut, daarna 429 (ook met de juiste code)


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

    def aantal(self, sleutel: str) -> int:
        """Hoeveel keer `sleutel` de laatste 60 s geteld werd (zonder zelf te tellen)."""
        nu = time.monotonic()
        with self._lock:
            q = self._hits.get(sleutel)
            return sum(1 for t in q if t >= nu - 60) if q else 0


_beheer_fouten = RateLimiter()


def controleer_beheer(inst, code: str | None, ip: str) -> tuple[int, str] | None:
    """Beheerrechten (weegschalen koppelen, producten toevoegen). None = toegelaten, anders (status, uitleg).

    Gescheiden van de gewone login (least privilege): medewerkers bevestigen bestellingen,
    enkel de beheerder (RACI: GramIQ-team / Lidl IT) wijzigt de configuratie."""
    if not inst.beheer_wachtwoord:
        if inst.productie:
            return 403, "Beheer is uitgeschakeld: stel GRAMIQ_BEHEER_WACHTWOORD in"
        return None                                   # demo zonder code
    if _beheer_fouten.aantal(ip) >= BEHEER_MAX_FOUTEN:
        return 429, "Te veel foute beheerderscodes, probeer over een minuut opnieuw"
    if code is None or not secrets.compare_digest(code.encode("utf-8", "replace"),
                                                  inst.beheer_wachtwoord.encode()):
        _beheer_fouten.toegestaan(ip, 10**9)          # fout tellen
        log.warning("Foute beheerderscode vanaf %s", ip)
        return 403, "Beheerderscode vereist of fout"
    return None


def _zelfde_herkomst(headers: dict) -> bool:
    """Komt een schrijfverzoek van het dashboard zelf (en niet van een andere website)?"""
    site = headers.get(b"sec-fetch-site")
    if site is not None and site not in (b"same-origin", b"none"):
        return False
    origin = headers.get(b"origin")
    if origin is not None:
        host = headers.get(b"x-forwarded-host") or headers.get(b"host") or b""
        rest = origin.split(b"://", 1)[-1]
        if origin == b"null" or rest.lower() != host.split(b",")[0].strip().lower():
            return False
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

        if scope.get("method", "GET").upper() in SCHRIJF_METHODES:
            if not _zelfde_herkomst(headers):
                log.warning("Schrijfverzoek van een andere herkomst geweigerd (%s, %s)", ip, pad)
                return await _antwoord(stuur_met_headers, 403, b'{"detail":"Enkel vanaf het dashboard zelf"}')
            soort = headers.get(b"content-type", b"").split(b";")[0].strip().lower()
            if soort != b"application/json":
                return await _antwoord(stuur_met_headers, 415, b'{"detail":"Enkel application/json"}')
            try:
                lengte = int(headers.get(b"content-length", b"0"))
            except ValueError:
                lengte = MAX_BODY_BYTES + 1
            if lengte > MAX_BODY_BYTES or b"chunked" in headers.get(b"transfer-encoding", b""):
                return await _antwoord(stuur_met_headers, 413, b'{"detail":"Verzoek te groot"}')

        return await self.app(scope, receive, stuur_met_headers)


async def _antwoord(send, status: int, body: bytes, extra=None):
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
                + (extra or [])})
    await send({"type": "http.response.body", "body": body})
