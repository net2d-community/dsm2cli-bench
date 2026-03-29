from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests


JsonDict = Dict[str, Any]


@dataclass
class Dsm2CliBenchClient:
    """
    Thin HTTP client for interacting with the dsm2cli API.

    This client is intentionally simple. It sends structured requests to the
    configured endpoint and returns parsed JSON responses.

    The benchmark suite is responsible for:
    - deciding which payload to send,
    - deciding how to persist request/response artifacts,
    - deciding how to aggregate results.

    This client only handles transport.
    """

    base_url: str = "http://127.0.0.1:8000"
    timeout_s: int = 300
    api_version: str = "v2"

    def _translate_url(self) -> str:
        return f"{self.base_url.rstrip('/')}/{self.api_version}/translate"

    def translate(self, payload: JsonDict) -> JsonDict:
        """
        Send a translation request to the dsm2cli API and return the parsed JSON response.

        Raises:
            requests.HTTPError: if the HTTP response is not successful.
            requests.RequestException: for transport-related failures.
            ValueError: if the response body is not valid JSON.
        """
        response = requests.post(
            self._translate_url(),
            json=payload,
            timeout=self.timeout_s,
        )
        response.raise_for_status()
        return response.json()

    def healthz(self) -> JsonDict:
        """
        Call the service health endpoint.
        """
        url = f"{self.base_url.rstrip('/')}/healthz"
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        return response.json()