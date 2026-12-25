# LoadLedger — Uncertainty-Aware Strength Analytics & Adaptive Planner for Hevy

![Tests](https://img.shields.io/badge/tests-14%20passed%20(0%20warnings)-10b981) [![Live Demo](https://img.shields.io/badge/Live%20Demo-GitHub%20Pages-0ea5e9)](https://kentsmallt.github.io/loadledger-hevy/) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> **Live Interactive Demo (Zero Install):** [https://kentsmallt.github.io/loadledger-hevy/](https://kentsmallt.github.io/loadledger-hevy/)

![LoadLedger Dashboard Preview](assets/dashboard-preview.png)

Built for the **Hevy Labs Hackathon** (targeting **Best Insight** & **Staff Favorite**).

LoadLedger turns raw Hevy workout logs into **honest, uncertainty-aware strength insights** and **user-confirmed next-session routines**. Unlike generic gym dashboards that plot overconfident 1RM lines from 15-rep sets or fabricate fatigue scores from three days of logs, LoadLedger explicitly tells lifters **what their Hevy data proves** and **what their data cannot say**.

## Architecture

```mermaid
flowchart LR
    U[Lifter / Hevy Judge] -->|DEMO_REPLAY or OAuth / API Key| UI[Zero-CDN Web UI<br/>docs/index.html]
    UI -->|GET /api/analyze & POST /api/hevy/analyze| SRV[Python Stdlib Server<br/>loadledger/server.py]
    SRV -->|OAuth Bearer or api-key| API[Official Hevy API v1<br/>api.hevyapp.com/v1]
    API -->|GET /v1/workouts & /v1/exercise_templates| ENG[Strength Science & Honesty Engine<br/>loadledger/engine.py]
    ENG -->|e1RM Ensemble + EWMA ACWR + Theil-Sen Plateau| UI
    UI -->|Explicit User Confirmation| SRV
    SRV -->|POST /v1/routines| API
```

## Key Features

1. **Multi-Formula e1RM with Honest Confidence Bands**: Combines Epley, Brzycki, and Lombardi equations (with RPE/RIR adjustment when logged), rendering a shaded uncertainty band and automatically downgrading confidence to `LOW` above 12 reps.
2. **Per-Muscle EWMA ACWR Fatigue Matrix (7d Acute : 28d Chronic)**: Tracks intensity-weighted set loads across muscle groups, highlighting the `0.80-1.30` sweet spot and flagging `>1.50` spikes for deloads — while **refusing to fabricate chronic baselines** when history spans `< 21 days` or `< 6 sessions`.
3. **Theil-Sen Robust Plateau Detector**: Separates `TRUE_PLATEAU` (flat e1RM slope `< +0.25%/wk` with climbing RPE) from `FATIGUE_MASKED` (acute overreach suppressing performance) and `INSUFFICIENT_DATA`.
4. **Data-Honesty Audit Ledger**: Side-by-side breakdown of *What Your Hevy Data Proves* vs. *What Your Data Cannot Say* (missing RPE coverage, high-rep distortion, sleep/nutrition confounders).
5. **User-Confirmed Next-Session Routine Builder**: Converts prescriptions into schema-validated Hevy `POST /v1/routines` payloads (`snake_case`, valid Hevy RPE enum `{6, 7, 7.5, 8, 8.5, 9, 9.5, 10}`, `rep_range`). Nothing is ever written to a Hevy account without explicit confirmation.

## Official Hevy API v1 Alignment

| Capability | Official Endpoint / URL | Auth Mode |
|---|---|---|
| OAuth 2.0 Authorize | `https://hevy.com/oauth/authorize` | Free during Hevy Labs (no Hevy Pro required) |
| OAuth 2.0 Token Exchange | `https://hevy.com/api/token` | `Authorization: Bearer <access_token>` |
| Personal Key (BYOK) | `https://api.hevyapp.com/v1/*` | `api-key: <HEVY_API_KEY>` |
| Workouts & Pagination | `GET /v1/workouts?page=&pageSize=10` | Auto-paginated with 429/5xx backoff |
| Exercise Templates | `GET /v1/exercise_templates?page=&pageSize=100` | Maps primary & secondary muscle groups |
| Adaptive Routine Sync | `POST /v1/routines` | Validated schema + explicit `user_confirmed=true` gate |

## Quick Start (Zero Dependencies — Python 3.11+ Stdlib Only)

```bash
# 1. Run the local server and open http://127.0.0.1:8787
python3 -m loadledger.server

# 2. Run the automated test suite (0 warnings, 100% pass)
pytest -v -W error

# 3. Optional: record a 1080p demo MP4 locally (requires Chrome + FFmpeg)
python3 scripts/record_demo.py
```

> **Synthetic Demo Disclosure**: The built-in `DEMO_REPLAY` profiles (`16-Week Powerbuilding Corpus` and `10-Day Sparse Honesty Stress Test`) are explicitly labeled **synthetic datasets** conforming strictly to Hevy API v1 schemas so judges can test every diagnostic immediately before connecting their own Hevy account.

## License

MIT License — see [LICENSE](LICENSE).
