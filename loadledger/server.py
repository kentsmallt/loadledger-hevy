"""LoadLedger local web & API server (Python stdlib ThreadingHTTPServer)."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import urllib.parse
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .demo_corpus import build_sparse_novice_corpus, build_synthetic_16_week_corpus
from .engine import analyze_training_history
from .hevy_client import (
    HevyAPIError,
    HevyAuthConfig,
    HevyClient,
    build_oauth_authorize_url,
    validate_routine_payload,
)

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"

DEMO_BUILDERS = {
    "synthetic_16w_powerbuilding": build_synthetic_16_week_corpus,
    "synthetic_sparse_honesty_test": build_sparse_novice_corpus,
}


def make_handler(static_dir: Path = DOCS_DIR) -> type[SimpleHTTPRequestHandler]:
    class LoadLedgerHandler(SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(static_dir), **kwargs)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0:
                return {}
            if length > 2_000_000:
                raise ValueError("Request body exceeds 2 MB limit.")
            raw = self.rfile.read(length)
            parsed = json.loads(raw.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("JSON body must be an object.")
            return parsed

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == "/api/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "service": "LoadLedger",
                        "hevy_api_base": "https://api.hevyapp.com",
                        "oauth_configured": bool(os.environ.get("HEVY_OAUTH_CLIENT_ID")),
                        "api_key_env_configured": bool(os.environ.get("HEVY_API_KEY")),
                    },
                )
                return

            if path == "/api/demo-profiles":
                profiles = []
                for key, builder in DEMO_BUILDERS.items():
                    c = builder()
                    profiles.append(
                        {
                            "profile_id": key,
                            "label": c["label"],
                            "is_synthetic": c["is_synthetic"],
                            "workout_count": len(c["workouts"]),
                            "notes": c["notes"],
                        }
                    )
                self._send_json(HTTPStatus.OK, {"profiles": profiles})
                return

            if path == "/api/analyze":
                profile = (qs.get("profile") or ["synthetic_16w_powerbuilding"])[0]
                if profile not in DEMO_BUILDERS:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown demo profile '{profile}'."})
                    return
                corpus = DEMO_BUILDERS[profile]()
                report = analyze_training_history(
                    corpus["workouts"],
                    corpus["templates"],
                    mode="DEMO_REPLAY",
                    is_synthetic=True,
                )
                report["profile_id"] = profile
                report["profile_label"] = corpus["label"]
                self._send_json(HTTPStatus.OK, report)
                return

            if path == "/api/oauth/authorize-url":
                client_id = (qs.get("client_id") or [os.environ.get("HEVY_OAUTH_CLIENT_ID", "")])[0]
                redirect_uri = (qs.get("redirect_uri") or [os.environ.get("HEVY_OAUTH_REDIRECT_URI", "http://127.0.0.1:8787/oauth/callback")])[0]
                if not client_id:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Provide client_id query param or set HEVY_OAUTH_CLIENT_ID."},
                    )
                    return
                state = secrets.token_urlsafe(16)
                url = build_oauth_authorize_url(client_id=client_id, redirect_uri=redirect_uri, state=state)
                self._send_json(HTTPStatus.OK, {"authorize_url": url, "state": state})
                return

            super().do_GET()

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            try:
                body = self._read_json_body()
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            if path == "/api/hevy/analyze":
                access_token = body.get("access_token") or os.environ.get("HEVY_OAUTH_ACCESS_TOKEN")
                api_key = body.get("api_key") or os.environ.get("HEVY_API_KEY")
                if not access_token and not api_key:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {
                            "error": (
                                "Missing credentials. Supply OAuth access_token or personal api_key "
                                "(never stored server-side), or use DEMO_REPLAY."
                            )
                        },
                    )
                    return
                try:
                    client = HevyClient(HevyAuthConfig(access_token=access_token, api_key=api_key))
                    workouts = client.fetch_all_workouts(max_pages=int(body.get("max_pages", 10)))
                    templates = client.fetch_all_exercise_templates(max_pages=5)
                    report = analyze_training_history(
                        workouts,
                        templates,
                        mode="LIVE_HEVY_API",
                        is_synthetic=False,
                    )
                    self._send_json(HTTPStatus.OK, report)
                except HevyAPIError as exc:
                    self._send_json(
                        exc.status_code or HTTPStatus.BAD_GATEWAY,
                        {"error": str(exc), "details": exc.body[:200]},
                    )
                return

            if path == "/api/routine/preview":
                routine_payload = body.get("payload")
                errors = validate_routine_payload(routine_payload) if isinstance(routine_payload, dict) else ["Missing 'payload' object."]
                self._send_json(
                    HTTPStatus.OK if not errors else HTTPStatus.BAD_REQUEST,
                    {"valid": len(errors) == 0, "errors": errors, "payload": routine_payload},
                )
                return

            if path == "/api/routine/push":
                if not body.get("user_confirmed"):
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Explicit user_confirmed=true is required before writing to a Hevy account."},
                    )
                    return
                access_token = body.get("access_token") or os.environ.get("HEVY_OAUTH_ACCESS_TOKEN")
                api_key = body.get("api_key") or os.environ.get("HEVY_API_KEY")
                payload = body.get("payload")
                if not access_token and not api_key:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Credentials required to push routine to Hevy."})
                    return
                try:
                    client = HevyClient(HevyAuthConfig(access_token=access_token, api_key=api_key))
                    created = client.create_routine(payload)
                    self._send_json(HTTPStatus.OK, {"status": "created", "routine": created})
                except (ValueError, HevyAPIError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint {path}"})

    return LoadLedgerHandler


def run_server(host: str = "127.0.0.1", port: int = 8787) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(DOCS_DIR))
    print(f"LoadLedger running at http://{host}:{port} (serving {DOCS_DIR})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run LoadLedger local server for Hevy Labs")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    run_server(host=args.host, port=args.port)
