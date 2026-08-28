"""Async JSON transport used by the STRATZ adapter."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final, Protocol

from curl_cffi.requests import AsyncSession, Response
from curl_cffi.requests.exceptions import InvalidJSONError, RequestException
from pydantic import JsonValue, TypeAdapter, ValidationError

from dota2_team_analyzer.exceptions import StratzError

JSON_VALUE_ADAPTER: Final[TypeAdapter[JsonValue]] = TypeAdapter(JsonValue)


class JsonTransport(Protocol):
    async def post_json(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        payload: Mapping[str, JsonValue],
    ) -> JsonValue: ...


class CurlCffiTransport:
    """Use curl_cffi because STRATZ currently challenges plain HTTP clients."""

    def __init__(
        self,
        session: AsyncSession[Response],
        connect_timeout_seconds: float,
        read_timeout_seconds: float,
    ) -> None:
        self._session = session
        self._timeout = (connect_timeout_seconds, read_timeout_seconds)

    async def post_json(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        payload: Mapping[str, JsonValue],
    ) -> JsonValue:
        try:
            response = await self._session.post(
                url,
                headers=dict(headers),
                json=dict(payload),
                timeout=self._timeout,
            )
            if response.status_code >= 400:
                raise StratzError(f"STRATZ returned HTTP {response.status_code}")
            raw = response.json()  # type: ignore[no-untyped-call]  # curl_cffi lacks a typed JSON method
            validated: JsonValue = JSON_VALUE_ADAPTER.validate_python(raw)
            return validated
        except RequestException as exc:
            raise StratzError(f"STRATZ HTTP request failed: {exc}") from exc
        except InvalidJSONError as exc:
            raise StratzError("STRATZ returned a non-JSON response") from exc
        except ValidationError as exc:
            raise StratzError("STRATZ returned an invalid JSON value") from exc
