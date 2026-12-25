# Hevy Labs Hackathon — Submission Ready Sheet

- **Event**: Hevy Labs Hackathon (https://www.hevyapp.com/labs/)
- **Official Rules**: https://www.hevyapp.com/labs/rules/
- **Deadline**: **2027-01-17 15:59 Asia/Taipei (UTC+8)** (2027-01-16 23:59 PST)
- **Primary Award Category**: **Best Insight (€1,000)** (automatically entered for **Staff Favorite €2,500** & **Community Choice €1,500** — up to **€5,000** total)
- **Submitter**: HAN JIANG · Email: `0xnut6@mail.grokbot.com` · GitHub: `kentsmallt`

## Copy-Paste Submission Form Fields

- **Project Name**: LoadLedger — Honest Strength Analytics & Adaptive Next-Session Planner for Hevy
- **One-Line Tagline**: Uncertainty-aware e1RM, EWMA ACWR fatigue guardrails, plateau detection, and user-confirmed next-session routines that stay honest about what your Hevy data can and cannot say.
- **Main Award Category**: Best Insight
- **Public Repository URL (after push)**: `https://github.com/kentsmallt/loadledger-hevy`
- **Live Interactive Demo URL (after GitHub Pages)**: `https://kentsmallt.github.io/loadledger-hevy/`
- **Project Description**:
  LoadLedger connects to your Hevy workout history via the official Hevy API v1 (OAuth 2.0 or personal `api-key`) and delivers statistically sound, uncertainty-aware coaching decisions:
  1. **Multi-Formula e1RM + Confidence Bands** (Epley/Brzycki/Lombardi + RPE/RIR adjustment) that honestly downgrade confidence above 12 reps.
  2. **Per-Muscle EWMA ACWR Fatigue Matrix (7d:28d)** that catches overreaching spikes (`>1.50`) while refusing to fabricate chronic baselines when history is `< 21 days`.
  3. **Theil-Sen Robust Plateau Detector** separating true strength plateaus from fatigue-masked dips.
  4. **Data-Honesty Audit Ledger** explicitly listing *What Your Data Proves* vs. *What Your Data Cannot Say*.
  5. **User-Confirmed `POST /v1/routines` Builder** generating schema-validated next-session routines with zero unapproved writes.
- **Judge Testing Instructions**:
  1. Open the live demo URL to test both built-in `DEMO_REPLAY` synthetic profiles (16-Week Powerbuilding Corpus + 10-Day Sparse Honesty Stress Test) in 5 seconds.
  2. To test with your own Hevy account, click **Connect Hevy Account**, paste a Hevy OAuth Bearer token (or personal `api-key` when running `python3 -m loadledger.server` locally), and inspect your real workouts, muscle ACWR matrix, and next-session routine diff preview.

## Pending External Approval Items (Not Executed Automatically)
1. **Create public GitHub repo & push**: Create `https://github.com/kentsmallt/loadledger-hevy`, push local `main` branch, and enable GitHub Pages on `/docs`.
2. **Register Hevy OAuth App**: Sign in to `https://developers.hevy.com/` using `0xnut6@mail.grokbot.com`, register LoadLedger OAuth app (free during Hevy Labs — no Hevy Pro required), and record the `client_id` (never commit secrets).
3. **Submit Official Hevy Labs Form**: Complete the Hevy Labs submission form (https://www.hevyapp.com/labs/) with the public repo, GitHub Pages URL, OAuth app ID, and demo video before **2027-01-17 15:59 Taipei**.
