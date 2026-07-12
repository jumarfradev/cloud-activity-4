"""HTTP adapter for token validation.

Implements ``AuthenticationPort`` by calling the authentication service's
``/introspect`` endpoint over HTTP (async, so a self-call within the same
process cannot deadlock). This is what keeps the files service decoupled from
authentication: it communicates over the network and never imports auth code or
reads its database.
"""

import httpx

from ..domain.ports import AuthenticationPort


class HttpAuthenticationService(AuthenticationPort):
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url

    async def introspect(self, token: str) -> int | None:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self._base_url}/introspect", headers={"Auth": token})
        except httpx.HTTPError:
            return None
        if response.status_code != httpx.codes.OK:
            return None
        return response.json().get("external_id")
