"""Comprehensive automated test suite for LoadLedger (pytest -v -W error, 0 warnings)."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from loadledger.demo_corpus import build_sparse_novice_corpus, build_synthetic_16_week_corpus
from loadledger.engine import (
    analyze_training_history,
    compute_ewma_acwr,
    estimate_e1rm_ensemble,
    theil_sen_slope_per_week,
)
from loadledger.hevy_client import (
    HEVY_OAUTH_AUTHORIZE_URL,
    HevyAPIError,
    HevyAuthConfig,
    HevyClient,
    build_oauth_authorize_url,
    snap_valid_rpe,
    validate_routine_payload,
)
from loadledger.server import make_handler


# --- 1. Strength Science & Data-Honesty Math Tests ---


def test_e1rm_ensemble_high_confidence_low_reps() -> None:
    res = estimate_e1rm_ensemble(weight_kg=100.0, reps=5, rpe=8.0)
    # 5 reps @ RPE 8 -> 2 RIR -> 7 effective reps -> ~121-123 kg
    assert 115.0 <= res["median_kg"] <= 128.0
    assert res["low_kg"] < res["median_kg"] < res["high_kg"]
    assert res["confidence"] == "HIGH"
    assert res["warning"] is None


def test_e1rm_ensemble_downgrades_high_rep_sets() -> None:
    res = estimate_e1rm_ensemble(weight_kg=60.0, reps=16, rpe=8.5)
    assert res["confidence"] == "LOW"
    assert res["warning"] is not None
    assert "12 reps" in res["warning"]


def test_e1rm_ensemble_handles_zero_or_invalid_inputs() -> None:
    res = estimate_e1rm_ensemble(weight_kg=0.0, reps=10)
    assert res["median_kg"] == 0.0
    assert res["confidence"] == "NONE"


def test_theil_sen_slope_robust_to_outlier() -> None:
    # Linear +2 kg/week with one wild outlier on day 21
    pts = [(0.0, 100.0), (7.0, 102.0), (14.0, 104.0), (21.0, 150.0), (28.0, 108.0), (35.0, 110.0)]
    slope = theil_sen_slope_per_week(pts)
    assert 1.8 <= slope <= 2.3


def test_ewma_acwr_detects_acute_spike() -> None:
    # 28 days steady load 4.0, then 7 days spiked to 9.0
    loads = [4.0] * 28 + [9.0] * 7
    acute, chronic, acwr = compute_ewma_acwr(loads)
    assert acute > chronic
    assert 1.35 < acwr < 1.45  # 2.25x load for 7d -> OVERREACHING_WATCH


# --- 2. Full Engine End-to-End & Honesty Guardrail Tests ---


def test_16_week_synthetic_corpus_detects_bench_plateau_and_quad_deload() -> None:
    corpus = build_synthetic_16_week_corpus()
    assert corpus["is_synthetic"] is True
    assert len(corpus["workouts"]) == 49

    report = analyze_training_history(
        corpus["workouts"],
        corpus["templates"],
        mode="DEMO_REPLAY",
        is_synthetic=True,
    )
    assert report["summary"]["workout_count"] == 49
    assert report["summary"]["span_days"] >= 105
    assert report["data_honesty"]["chronic_baseline_valid"] is True
    assert report["data_honesty"]["rpe_signal_valid"] is True
    assert report["next_routine_schema_valid"] is True
    assert report["next_routine_schema_errors"] == []

    # Verify Bench Press is classified as TRUE_PLATEAU
    lifts_by_id = {l["exercise_template_id"]: l for l in report["lifts"]}
    assert lifts_by_id["79D0BB3A"]["trend_status"] == "TRUE_PLATEAU"

    # Verify Squat / Quadriceps triggers FATIGUE_MASKED or DELOAD_RECOMMENDED
    quad = next(m for m in report["muscle_fatigue"] if m["muscle_group"] == "quadriceps")
    assert quad["status"] in {"DELOAD_RECOMMENDED", "OVERREACHING_WATCH"}
    assert quad["acwr"] is not None and quad["acwr"] > 1.30

    # Verify Pull Up (15 reps) is honestly flagged as LOW confidence
    assert lifts_by_id["1B2B1E7C"]["e1rm_confidence"] == "LOW"

    # Verify Deadpool/Deadlift is PROGRESSING
    assert lifts_by_id["C6272009"]["trend_status"] == "PROGRESSING"


def test_sparse_novice_corpus_refuses_fake_chronic_baseline() -> None:
    corpus = build_sparse_novice_corpus()
    report = analyze_training_history(
        corpus["workouts"],
        corpus["templates"],
        mode="DEMO_REPLAY",
        is_synthetic=True,
    )
    assert report["data_honesty"]["chronic_baseline_valid"] is False
    assert report["data_honesty"]["rpe_signal_valid"] is False
    assert report["summary"]["overall_readiness"] == "BUILDING_BASELINE"
    for m in report["muscle_fatigue"]:
        assert m["status"] == "INSUFFICIENT_HISTORY"
        assert m["acwr"] is None
    cannot_text = " ".join(report["data_honesty"]["what_data_cannot_say"])
    assert "21 days" in cannot_text
    assert "RPE" in cannot_text


def test_empty_workouts_graceful_response() -> None:
    report = analyze_training_history([], [], mode="LIVE_HEVY_API", is_synthetic=False)
    assert report["summary"]["workout_count"] == 0
    assert report["summary"]["overall_readiness"] == "INSUFFICIENT_DATA"
    assert report["next_routine_preview"] is None


# --- 3. Hevy API v1 Client, OAuth, Pagination, Retry & Schema Tests ---


def test_oauth_authorize_url_builder() -> None:
    url = build_oauth_authorize_url(
        client_id="hevy_client_123",
        redirect_uri="https://example.com/oauth/callback",
        state="csrf_token_abc",
    )
    assert url.startswith(HEVY_OAUTH_AUTHORIZE_URL + "?")
    assert "client_id=hevy_client_123" in url
    assert "response_type=code" in url
    assert "state=csrf_token_abc" in url
    assert "workouts%3Aread" in url


def test_hevy_auth_headers_oauth_and_apikey() -> None:
    oauth_h = HevyAuthConfig(access_token="tok_xyz").headers()
    assert oauth_h["Authorization"] == "Bearer tok_xyz"
    assert "api-key" not in oauth_h

    key_h = HevyAuthConfig(api_key="uuid-key-123").headers()
    assert key_h["api-key"] == "uuid-key-123"
    assert "Authorization" not in key_h

    with pytest.raises(ValueError):
        HevyAuthConfig().headers()


def test_snap_valid_rpe_and_routine_payload_validation() -> None:
    assert snap_valid_rpe(7.6) == 7.5
    assert snap_valid_rpe(6.4) == 6.0
    assert snap_valid_rpe(11.0) == 10.0
    assert snap_valid_rpe(None) is None

    bad_payload: dict[str, Any] = {
        "routine": {
            "title": "Bad",
            "exercises": [
                {
                    "exercise_template_id": "79D0BB3A",
                    "supersets_id": None,  # wrong plural key for request!
                    "sets": [{"type": "normal", "weight_kg": 80, "reps": 5, "rpe": 6.5}],
                }
            ],
        }
    }
    errs = validate_routine_payload(bad_payload)
    assert any("superset_id" in e for e in errs)
    assert any("rpe" in e for e in errs)


def test_hevy_client_pagination_and_429_retry() -> None:
    calls: list[str] = []
    sleeps: list[float] = []

    def fake_transport(req: urllib.request.Request, timeout: float) -> tuple[int, dict[str, str], bytes]:
        calls.append(req.full_url)
        if len(calls) == 1:
            return 429, {"Retry-After": "0.01"}, b'{"error":"rate limited"}'
        if "page=1" in req.full_url:
            body = json.dumps({"page": 1, "page_count": 2, "workouts": [{"id": "w1"}, {"id": "w2"}]})
            return 200, {}, body.encode("utf-8")
        body = json.dumps({"page": 2, "page_count": 2, "workouts": [{"id": "w3"}]})
        return 200, {}, body.encode("utf-8")

    client = HevyClient(
        HevyAuthConfig(access_token="bearer-test"),
        transport=fake_transport,
        sleep_fn=sleeps.append,
    )
    workouts = client.fetch_all_workouts(max_pages=5)
    assert [w["id"] for w in workouts] == ["w1", "w2", "w3"]
    assert len(sleeps) == 1
    assert any("pageSize=10" in u for u in calls)


def test_hevy_client_raises_on_401_without_retry() -> None:
    attempts = 0

    def fake_transport(req: urllib.request.Request, timeout: float) -> tuple[int, dict[str, str], bytes]:
        nonlocal attempts
        attempts += 1
        return 401, {}, b'{"error":"unauthorized"}'

    client = HevyClient(HevyAuthConfig(api_key="bad-key"), transport=fake_transport, sleep_fn=lambda _: None)
    with pytest.raises(HevyAPIError) as exc_info:
        client.get_user_info()
    assert exc_info.value.status_code == 401
    assert attempts == 1


# --- 4. Local HTTP Server Integration Tests ---


@pytest.fixture()
def live_server(tmp_path: Path):
    (tmp_path / "index.html").write_text("<!doctype html><title>LoadLedger</title>", encoding="utf-8")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(tmp_path))
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        srv.shutdown()
        srv.server_close()


def _http_json(url: str, method: str = "GET", payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_server_endpoints_health_analyze_and_safety_gates(live_server: str) -> None:
    st, health = _http_json(f"{live_server}/api/health")
    assert st == 200
    assert health["status"] == "ok"

    st, profiles = _http_json(f"{live_server}/api/demo-profiles")
    assert st == 200
    assert len(profiles["profiles"]) == 2

    st, report = _http_json(f"{live_server}/api/analyze?profile=synthetic_16w_powerbuilding")
    assert st == 200
    assert report["summary"]["workout_count"] == 49
    assert report["next_routine_schema_valid"] is True

    # Safety gate: routine push MUST reject without explicit user_confirmed=True
    st, blocked = _http_json(
        f"{live_server}/api/routine/push",
        method="POST",
        payload={"payload": report["next_routine_preview"], "user_confirmed": False},
    )
    assert st == 400
    assert "user_confirmed" in blocked["error"]

    # OAuth authorize URL generation
    st, oauth = _http_json(f"{live_server}/api/oauth/authorize-url?client_id=demo_cid")
    assert st == 200
    assert oauth["authorize_url"].startswith(HEVY_OAUTH_AUTHORIZE_URL)
