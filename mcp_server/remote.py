"""Opt-in protected resource for an operator-managed OAuth authorization server."""

import os
import time
from urllib.parse import urlsplit
import httpx
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from backend.database.session import Session
from mcp_server.access import RemoteBinding, Grant
from mcp_server.server import build_server


class Verifier:
    def __init__(self, issuer, resource, endpoint, client_id, secret, transport=None):
        for url in (issuer, resource, endpoint):
            u = urlsplit(url)
            if (
                u.scheme != "https"
                or not u.hostname
                or u.username
                or u.password
                or u.fragment
                or u.query
            ):
                raise ValueError("Configure fixed HTTPS OAuth URLs.")
        if not client_id or not secret:
            raise ValueError("Configure confidential introspection credentials.")
        self.issuer, self.resource, self.endpoint = issuer, resource, endpoint
        self.auth = (client_id, secret)
        self.transport = transport

    async def verify_token(self, token):
        if not token or len(token) > 12000:
            return None
        try:
            async with httpx.AsyncClient(
                transport=self.transport,
                timeout=5,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                async with client.stream(
                    "POST",
                    self.endpoint,
                    auth=self.auth,
                    data={"token": token, "token_type_hint": "access_token"},
                ) as r:
                    r.raise_for_status()
                    raw = bytearray()
                    async for part in r.aiter_bytes():
                        raw.extend(part)
                        if len(raw) > 32000:
                            return None
            import json

            v = json.loads(raw)
            aud = v["aud"]
            exp = v["exp"]
            scopes = v["scope"].split()
            if (
                v["active"] is not True
                or v["iss"] != self.issuer
                or self.resource not in (aud if isinstance(aud, list) else [aud])
                or not isinstance(exp, (int, float))
                or exp <= time.time()
                or "ontobridge.read" not in scopes
            ):
                return None
            with Session() as db:
                binding = db.get(RemoteBinding, v["ontobridge_grant"])
                if (
                    not binding
                    or binding.issuer != self.issuer
                    or binding.subject != v["sub"]
                ):
                    return None
                g = db.get(Grant, binding.grant_id)
                if not g or g.expires <= time.time():
                    return None
                return AccessToken(
                    token=token,
                    client_id=v["client_id"],
                    subject=v["sub"],
                    scopes=scopes,
                    expires_at=int(min(exp, g.expires)),
                    resource=self.resource,
                    claims={"grant_id": binding.grant_id},
                )
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return None


def main():
    issuer = os.environ["ONTO_OAUTH_ISSUER"]
    resource = os.environ["ONTO_OAUTH_RESOURCE"]
    if urlsplit(resource).path != "/mcp":
        raise ValueError("Use the /mcp path on a dedicated HTTPS origin.")
    v = Verifier(
        issuer,
        resource,
        os.environ["ONTO_OAUTH_INTROSPECTION"],
        os.environ["ONTO_OAUTH_CLIENT_ID"],
        os.environ["ONTO_OAUTH_CLIENT_SECRET"],
    )
    host = urlsplit(resource).netloc
    server = build_server(
        token_verifier=v,
        auth=AuthSettings(
            issuer_url=issuer,
            resource_server_url=resource,
            required_scopes=["ontobridge.read"],
            validate_token_resource=True,
        ),
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[host],
            allowed_origins=["https://" + host],
        ),
    )
    server.run("streamable-http")


if __name__ == "__main__":
    main()
