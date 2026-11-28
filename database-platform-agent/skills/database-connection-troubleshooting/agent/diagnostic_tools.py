"""Read-only connection diagnostic tools and data-source adapters."""
import json
import socket
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class FixtureSource:
    """Local data source; authorization here is only a simulation."""
    def __init__(self, fixture):
        self.fixture = fixture

    def authorized(self, request):
        return (self.fixture.get("authorized") is True and self.fixture.get("target") == request["target"]
                and self.fixture.get("environment") == request["environment"])

    def fetch(self, kind, request):
        return self.fixture.get("checks", {}).get(kind)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class HttpReadOnlySource:
    """HTTPS adapter to a preconfigured diagnostic service, not an auth boundary.

    The caller must provide an authorization callback backed by trusted identity.
    The remote service must also authenticate and authorize every request.
    """
    ENDPOINTS = {"instance_health": "/instance-health", "connection_capacity": "/connection-capacity", "network_path": "/network-path"}
    def __init__(self, base_url, authorize, *, headers=None, timeout=5, opener=None):
        parsed = urlsplit(base_url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("base_url must be an HTTPS service URL without credentials, query or fragment")
        if not callable(authorize) or not 0 < timeout <= 30:
            raise ValueError("authorization callback and bounded timeout are required")
        self.base_url = base_url.rstrip("/")
        self.authorize = authorize
        self.headers = dict(headers or {})
        self.timeout = timeout
        self.opener = opener or build_opener(NoRedirect())

    def authorized(self, request):
        return self.authorize(request) is True

    def fetch(self, kind, request):
        if not self.authorized(request):
            raise PermissionError("target not authorized")
        if kind not in self.ENDPOINTS:
            raise ValueError("unknown diagnostic endpoint")
        params = {key: request[key] for key in ("target", "environment", "start", "end")}
        url = self.base_url + self.ENDPOINTS[kind] + "?" + urlencode(params)
        try:
            with self.opener.open(Request(url, headers={**self.headers, "Accept": "application/json"}, method="GET"), timeout=self.timeout) as response:
                body = response.read(65537)
            if len(body) > 65536:
                return {"error": "response_too_large"}
            data = json.loads(body.decode("utf-8"))
            if not isinstance(data, dict):
                return {"error": "invalid_response"}
            if data.get("target") != request["target"] or data.get("environment") != request["environment"]:
                return {"error": "response_scope_mismatch"}
            return data
        except HTTPError as exc:
            return {"error": "authorization_denied" if exc.code in (401, 403) else "http_error"}
        except (TimeoutError, socket.timeout):
            return {"error": "timeout"}
        except URLError as exc:
            return {"error": "timeout" if isinstance(exc.reason, (TimeoutError, socket.timeout)) else "service_unavailable"}
        except (ValueError, UnicodeError, OSError):
            return {"error": "invalid_or_unavailable_response"}


def instance_health(source, request):
    return source.fetch("instance_health", request)


def connection_capacity(source, request):
    return source.fetch("connection_capacity", request)


def network_path(source, request):
    return source.fetch("network_path", request)


class DiagnosticTools:
    """Explicit registry mapping versioned runbook names to implementations."""
    REGISTRY = {"instance_health": instance_health, "connection_capacity": connection_capacity, "network_path": network_path}

    def __init__(self, source):
        self.source = source

    def authorized(self, request):
        return self.source.authorized(request)

    def read(self, name, request):
        if not self.authorized(request):
            raise PermissionError("target not authorized")
        if name not in self.REGISTRY:
            raise ValueError("tool not allowlisted")
        return self.REGISTRY[name](self.source, request)
