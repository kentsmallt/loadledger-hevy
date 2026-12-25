"""Official Hevy API v1 & OAuth 2.0 client (stdlib-only, zero external deps).

Verified against https://developers.hevy.com/ and https://api.hevyapp.com/docs/:
- Base URL: https://api.hevyapp.com
- OAuth Authorize: https://hevy.com/oauth/authorize
- OAuth Token Exchange: https://hevy.com/api/token
- Auth Headers:
  - OAuth 2.0: Authorization: Bearer <access_token> (no Hevy Pro required during Hevy Labs)
  - Personal API Key: api-key: <HEVY_API_KEY>
- Pagination limits:
  - workouts, routines, routine_folders, workout events: max pageSize = 10
  - exercise_templates: max pageSize = 100
- All request/response fields use snake_case; weights in weight_kg; RPE in {6,7,7.5,8,8.5,9,9.5,10}.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

HEVY_API_BASE = "https://api.hevyapp.com"
HEVY_OAUTH_AUTHORIZE_URL = "https://hevy.com/oauth/authorize"
HEVY_OAUTH_TOKEN_URL = "https://hevy.com/api/token"

VALID_RPE_VALUES = frozenset({6, 6.0, 7, 7.0, 7.5, 8, 8.0, 8.5, 9, 9.0, 9.5, 10, 10.0})
VALID_SET_TYPES = frozenset({"warmup", "normal", "failure", "dropset"})


class HevyAPIError(RuntimeError):
    """Structured error raised when Hevy API returns a non-2xx status or invalid payload."""

    def __init__(self, message: str, status_code: int | None = None, body: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


@dataclass(frozen=True)
class HevyAuthConfig:
    """Authentication configuration: either OAuth Bearer token or personal api-key."""

    access_token: str | None = None
    api_key: str | None = None

    def headers(self) -> dict[str, str]:
        if self.access_token:
            return {
                "Authorization": f"Bearer {self.access_token.strip()}",
                "Accept": "application/json",
                "User-Agent": "LoadLedger/1.0 (Hevy Labs)",
            }
        if self.api_key:
            return {
                "api-key": self.api_key.strip(),
                "Accept": "application/json",
                "User-Agent": "LoadLedger/1.0 (Hevy Labs)",
            }
        raise ValueError("Provide either access_token (Hevy OAuth) or api_key (Hevy Pro).")


def build_oauth_authorize_url(
    client_id: str,
    redirect_uri: str,
    state: str,
    scope: str = "workouts:read routines:read routines:write exercise_templates:read",
) -> str:
    """Construct the official Hevy OAuth 2.0 authorization URL."""
    if not client_id.strip():
        raise ValueError("client_id is required")
    if not redirect_uri.strip():
        raise ValueError("redirect_uri is required")
    if not state.strip():
        raise ValueError("state is required for CSRF protection")
    params = urllib.parse.urlencode(
        {
            "client_id": client_id.strip(),
            "redirect_uri": redirect_uri.strip(),
            "response_type": "code",
            "scope": scope.strip(),
            "state": state.strip(),
        }
    )
    return f"{HEVY_OAUTH_AUTHORIZE_URL}?{params}"


def snap_valid_rpe(value: float | None) -> float | None:
    """Snap an RPE estimate to Hevy API's officially accepted RPE enum values."""
    if value is None:
        return None
    allowed = [6.0, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5, 10.0]
    clamped = max(6.0, min(10.0, float(value)))
    return min(allowed, key=lambda candidate: abs(candidate - clamped))


def validate_routine_payload(payload: dict[str, Any]) -> list[str]:
    """Validate a POST /v1/routines request body against official Hevy API constraints."""
    errors: list[str] = []
    if not isinstance(payload, dict) or "routine" not in payload:
        return ["Top-level payload must be wrapped in a 'routine' key."]
    routine = payload["routine"]
    if not isinstance(routine, dict):
        return ["'routine' must be an object."]
    if not routine.get("title") or not isinstance(routine["title"], str):
        errors.append("'routine.title' must be a non-empty string.")
    exercises = routine.get("exercises")
    if not isinstance(exercises, list) or not exercises:
        errors.append("'routine.exercises' must be a non-empty list.")
        return errors
    for idx, ex in enumerate(exercises):
        if not ex.get("exercise_template_id"):
            errors.append(f"exercises[{idx}].exercise_template_id is required.")
        if "supersets_id" in ex:
            errors.append(f"exercises[{idx}] must use 'superset_id' (singular) in requests.")
        sets = ex.get("sets")
        if not isinstance(sets, list) or not sets:
            errors.append(f"exercises[{idx}].sets must be a non-empty list.")
            continue
        for s_idx, s in enumerate(sets):
            st = s.get("type")
            if st not in VALID_SET_TYPES:
                errors.append(f"exercises[{idx}].sets[{s_idx}].type '{st}' invalid.")
            rpe = s.get("rpe")
            if rpe is not None and float(rpe) not in VALID_RPE_VALUES:
                errors.append(f"exercises[{idx}].sets[{s_idx}].rpe '{rpe}' not in allowed Hevy RPE enum.")
            rr = s.get("rep_range")
            if rr is not None:
                if not isinstance(rr, dict) or "start" not in rr or "end" not in rr:
                    errors.append(f"exercises[{idx}].sets[{s_idx}].rep_range must have start & end.")
                elif int(rr["start"]) > int(rr["end"]):
                    errors.append(f"exercises[{idx}].sets[{s_idx}].rep_range start > end.")
    return errors


class HevyClient:
    """Resilient Hevy API v1 client with pagination, 429/5xx backoff, and injectable transport."""

    def __init__(
        self,
        auth: HevyAuthConfig,
        *,
        base_url: str = HEVY_API_BASE,
        timeout_seconds: float = 15.0,
        max_retries: int = 3,
        backoff_base: float = 0.4,
        transport: Callable[[urllib.request.Request, float], tuple[int, dict[str, str], bytes]] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.auth = auth
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self._transport = transport or self._default_transport
        self._sleep = sleep_fn

    @staticmethod
    def _default_transport(
        request: urllib.request.Request,
        timeout: float,
    ) -> tuple[int, dict[str, str], bytes]:
        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                return resp.status, dict(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as exc:
            body = exc.read() if exc.fp is not None else b""
            return exc.code, dict(exc.headers.items()) if exc.headers else {}, body
        except urllib.error.URLError as exc:
            raise HevyAPIError(f"Network error contacting Hevy API: {exc.reason}") from exc

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        if query:
            clean_query = {k: v for k, v in query.items() if v is not None}
            if clean_query:
                url = f"{url}?{urllib.parse.urlencode(clean_query)}"

        headers = self.auth.headers()
        data_bytes: bytes | None = None
        if body is not None:
            data_bytes = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
            status, resp_headers, raw = self._transport(req, self.timeout_seconds)
            text = raw.decode("utf-8", errors="replace")

            if 200 <= status < 300:
                if not text.strip():
                    return {}
                try:
                    parsed = json.loads(text)
                    return parsed if isinstance(parsed, dict) else {"data": parsed}
                except json.JSONDecodeError as exc:
                    raise HevyAPIError("Hevy API returned malformed JSON.", status_code=status, body=text[:300]) from exc

            if status in {429, 500, 502, 503, 504} and attempt < self.max_retries:
                retry_after = resp_headers.get("Retry-After") or resp_headers.get("retry-after")
                delay = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else (
                    self.backoff_base * (2 ** attempt)
                )
                self._sleep(min(delay, 10.0))
                last_err = HevyAPIError(f"Transient HTTP {status} from Hevy API", status_code=status, body=text[:300])
                continue

            raise HevyAPIError(
                f"Hevy API request {method} {path} failed with HTTP {status}.",
                status_code=status,
                body=text[:400],
            )

        raise last_err or HevyAPIError(f"Hevy API request {method} {path} failed after retries.")

    def get_user_info(self) -> dict[str, Any]:
        return self._request_json("GET", "/v1/user/info")

    def get_workout_count(self) -> int:
        res = self._request_json("GET", "/v1/workouts/count")
        return int(res.get("workout_count", 0))

    def list_workouts(self, *, page: int = 1, page_size: int = 10) -> dict[str, Any]:
        clamped_size = max(1, min(10, int(page_size)))
        return self._request_json("GET", "/v1/workouts", query={"page": max(1, int(page)), "pageSize": clamped_size})

    def fetch_all_workouts(self, *, max_pages: int = 20) -> list[dict[str, Any]]:
        workouts: list[dict[str, Any]] = []
        page = 1
        while page <= max_pages:
            res = self.list_workouts(page=page, page_size=10)
            batch = res.get("workouts", [])
            if not isinstance(batch, list) or not batch:
                break
            workouts.extend(batch)
            page_count = int(res.get("page_count", page))
            if page >= page_count:
                break
            page += 1
        return workouts

    def list_exercise_templates(self, *, page: int = 1, page_size: int = 100) -> dict[str, Any]:
        clamped_size = max(1, min(100, int(page_size)))
        return self._request_json(
            "GET", "/v1/exercise_templates", query={"page": max(1, int(page)), "pageSize": clamped_size}
        )

    def fetch_all_exercise_templates(self, *, max_pages: int = 10) -> list[dict[str, Any]]:
        templates: list[dict[str, Any]] = []
        page = 1
        while page <= max_pages:
            res = self.list_exercise_templates(page=page, page_size=100)
            batch = res.get("exercise_templates", [])
            if not isinstance(batch, list) or not batch:
                break
            templates.extend(batch)
            page_count = int(res.get("page_count", page))
            if page >= page_count:
                break
            page += 1
        return templates

    def list_routines(self, *, page: int = 1, page_size: int = 10) -> dict[str, Any]:
        clamped_size = max(1, min(10, int(page_size)))
        return self._request_json("GET", "/v1/routines", query={"page": max(1, int(page)), "pageSize": clamped_size})

    def create_routine(self, payload: dict[str, Any]) -> dict[str, Any]:
        errors = validate_routine_payload(payload)
        if errors:
            raise ValueError("Invalid Hevy routine payload: " + "; ".join(errors))
        return self._request_json("POST", "/v1/routines", body=payload)
