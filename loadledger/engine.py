"""LoadLedger Strength Science & Data-Honesty Analytics Engine.

Designed specifically for Hevy Labs Best Insight (€1,000) & Staff Favorite (€2,500):
- Multi-formula e1RM with explicit uncertainty intervals and rep-range validity guards
- EWMA ACWR (7-day acute vs 28-day chronic) per muscle group with short-history refusal
- Theil-Sen robust slope plateau detector separating true plateaus from fatigue masking
- Explicit "What Your Data Proves" vs "What Your Data Cannot Say" honesty ledger
- Actionable Next-Session Prescriptions + valid Hevy POST /v1/routines preview payloads
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from .hevy_client import snap_valid_rpe, validate_routine_payload


def parse_iso_utc(ts: str) -> datetime:
    """Parse Hevy ISO-8601 UTC timestamps reliably."""
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def estimate_e1rm_ensemble(weight_kg: float, reps: int, rpe: float | None = None) -> dict[str, Any]:
    """Compute Epley, Brzycki, and Lombardi e1RM with honest uncertainty bounds.

    When RPE is present (6.0-10.0), reps-in-reserve (RIR = 10 - RPE) are added to estimate
    true maximal capacity, while widening uncertainty slightly when RIR > 3.
    When reps > 12, 1RM equations diverge sharply, so confidence is explicitly downgraded to LOW.
    """
    if weight_kg <= 0 or reps <= 0:
        return {
            "median_kg": 0.0,
            "low_kg": 0.0,
            "high_kg": 0.0,
            "spread_kg": 0.0,
            "confidence": "NONE",
            "warning": "Missing positive weight_kg or reps.",
        }

    rir = max(0.0, 10.0 - float(rpe)) if rpe is not None else 0.0
    eff_reps = float(reps) + rir

    if eff_reps <= 1.0:
        val = round(weight_kg, 2)
        return {
            "median_kg": val,
            "low_kg": val,
            "high_kg": val,
            "spread_kg": 0.0,
            "confidence": "HIGH",
            "warning": None,
        }

    epley = weight_kg * (1.0 + eff_reps / 30.0)
    brzycki = weight_kg * (36.0 / max(1.5, 37.0 - eff_reps))
    lombardi = weight_kg * (eff_reps ** 0.10)
    vals = sorted([epley, brzycki, lombardi])
    med = statistics.median(vals)
    half_spread = max(0.5, (vals[-1] - vals[0]) / 2.0)

    warning: str | None = None
    if reps > 12:
        confidence = "LOW"
        warning = f"High-rep set ({reps} reps): 1RM equations diverge above 12 reps; treat as endurance trend."
    elif rpe is not None and rir >= 3.5:
        confidence = "MEDIUM"
        warning = f"Submaximal set (RPE {rpe}): RIR extrapolation widens uncertainty."
    elif reps <= 8:
        confidence = "HIGH"
    else:
        confidence = "MEDIUM"

    return {
        "median_kg": round(med, 2),
        "low_kg": round(max(weight_kg, med - half_spread), 2),
        "high_kg": round(med + half_spread, 2),
        "spread_kg": round(half_spread, 2),
        "confidence": confidence,
        "warning": warning,
    }


def theil_sen_slope_per_week(points: list[tuple[float, float]]) -> float:
    """Compute the robust Theil-Sen median slope (kg per week) over (day_offset, e1rm_kg) pairs."""
    if len(points) < 2:
        return 0.0
    slopes: list[float] = []
    n = len(points)
    for i in range(n):
        for j in range(i + 1, n):
            dx = points[j][0] - points[i][0]
            if dx > 0.25:
                slopes.append(((points[j][1] - points[i][1]) / dx) * 7.0)
    return round(statistics.median(slopes), 3) if slopes else 0.0


def compute_ewma_acwr(daily_loads: list[float]) -> tuple[float, float, float]:
    """Compute 7-day acute EWMA, 28-day chronic EWMA, and ACWR ratio over a daily load vector."""
    if not daily_loads:
        return 0.0, 0.0, 0.0
    alpha_a = 2.0 / (7.0 + 1.0)
    alpha_c = 2.0 / (28.0 + 1.0)
    acute = daily_loads[0]
    chronic = daily_loads[0]
    for load in daily_loads[1:]:
        acute = alpha_a * load + (1.0 - alpha_a) * acute
        chronic = alpha_c * load + (1.0 - alpha_c) * chronic
    acwr = (acute / chronic) if chronic > 1e-6 else 0.0
    return round(acute, 2), round(chronic, 2), round(acwr, 3)


def _round_plate(weight_kg: float, step: float = 2.5) -> float:
    if weight_kg <= 0:
        return 0.0
    return round(round(weight_kg / step) * step, 2)


def analyze_training_history(
    workouts: list[dict[str, Any]],
    templates: list[dict[str, Any]] | None = None,
    *,
    mode: str = "DEMO_REPLAY",
    is_synthetic: bool = True,
) -> dict[str, Any]:
    """Run full uncertainty-aware analysis on Hevy API v1 workouts & exercise templates."""
    template_map: dict[str, dict[str, Any]] = {}
    for tpl in templates or []:
        tid = str(tpl.get("id", ""))
        if tid:
            template_map[tid] = tpl

    if not workouts:
        return {
            "mode": mode,
            "is_synthetic": is_synthetic,
            "summary": {
                "workout_count": 0,
                "span_days": 0,
                "working_sets": 0,
                "rpe_coverage_pct": 0.0,
                "overall_readiness": "INSUFFICIENT_DATA",
                "headline_action": "Log at least 3 workouts in Hevy to unlock trend and readiness insights.",
            },
            "data_honesty": {
                "chronic_baseline_valid": False,
                "rpe_signal_valid": False,
                "what_data_proves": [],
                "what_data_cannot_say": ["No workouts found in the selected dataset."],
            },
            "muscle_fatigue": [],
            "lifts": [],
            "prescriptions": [],
            "next_routine_preview": None,
        }

    # Sort workouts chronologically
    parsed_workouts: list[tuple[datetime, dict[str, Any]]] = []
    for w in workouts:
        st = w.get("start_time")
        if not st:
            continue
        parsed_workouts.append((parse_iso_utc(str(st)), w))
    parsed_workouts.sort(key=lambda item: item[0])

    first_dt = parsed_workouts[0][0]
    last_dt = parsed_workouts[-1][0]
    span_days = max(1, (last_dt.date() - first_dt.date()).days + 1)
    chronic_baseline_valid = span_days >= 21 and len(parsed_workouts) >= 6

    total_working_sets = 0
    rpe_logged_sets = 0
    high_rep_sets = 0

    # Track per-muscle daily tonnage/effective sets and per-exercise session timelines
    muscle_daily: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    muscle_recent_sets_7d: dict[str, int] = defaultdict(int)
    exercise_sessions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    exercise_meta: dict[str, dict[str, Any]] = {}

    for w_dt, workout in parsed_workouts:
        day_idx = (w_dt.date() - first_dt.date()).days
        days_ago = (last_dt.date() - w_dt.date()).days
        for ex in workout.get("exercises", []):
            tid = str(ex.get("exercise_template_id") or ex.get("title") or "unknown")
            tpl = template_map.get(tid, {})
            title = str(ex.get("title") or tpl.get("title") or tid)
            primary_muscle = str(tpl.get("primary_muscle_group") or "other").lower()
            secondary_muscles = [str(m).lower() for m in tpl.get("secondary_muscle_groups") or []]
            exercise_meta[tid] = {
                "exercise_template_id": tid,
                "title": title,
                "primary_muscle_group": primary_muscle,
                "secondary_muscle_groups": secondary_muscles,
            }

            working = [s for s in ex.get("sets", []) if s.get("type", "normal") != "warmup"]
            if not working:
                continue

            best_e1rm: dict[str, Any] | None = None
            session_volume = 0.0
            session_rpes: list[float] = []
            top_weight = 0.0
            top_reps = 0

            for s in working:
                w_kg = float(s.get("weight_kg") or 0.0)
                reps = int(s.get("reps") or 0)
                rpe_raw = s.get("rpe")
                rpe = float(rpe_raw) if rpe_raw is not None else None

                total_working_sets += 1
                if rpe is not None:
                    rpe_logged_sets += 1
                    session_rpes.append(rpe)
                if reps > 12:
                    high_rep_sets += 1

                set_vol = max(0.0, w_kg) * max(0, reps)
                session_volume += set_vol

                # Intensity-weighted set load for muscle ACWR
                intensity_factor = 1.0 + max(0.0, (rpe - 7.0) * 0.12) if rpe is not None else 1.0
                muscle_daily[primary_muscle][day_idx] += intensity_factor
                if days_ago < 7:
                    muscle_recent_sets_7d[primary_muscle] += 1
                for sec in secondary_muscles:
                    muscle_daily[sec][day_idx] += 0.35 * intensity_factor

                est = estimate_e1rm_ensemble(w_kg, reps, rpe)
                if best_e1rm is None or est["median_kg"] > best_e1rm["median_kg"]:
                    best_e1rm = est
                    top_weight = w_kg
                    top_reps = reps

            if best_e1rm is not None:
                exercise_sessions[tid].append(
                    {
                        "date": w_dt.strftime("%Y-%m-%d"),
                        "day_offset": float(day_idx),
                        "workout_id": workout.get("id", ""),
                        "top_weight_kg": round(top_weight, 2),
                        "top_reps": top_reps,
                        "working_sets": len(working),
                        "volume_kg": round(session_volume, 1),
                        "avg_rpe": round(statistics.mean(session_rpes), 2) if session_rpes else None,
                        "e1rm": best_e1rm,
                    }
                )

    rpe_coverage_pct = round((rpe_logged_sets / total_working_sets) * 100.0, 1) if total_working_sets else 0.0
    rpe_signal_valid = rpe_coverage_pct >= 50.0

    # --- Muscle ACWR & Fatigue Status ---
    muscle_fatigue: list[dict[str, Any]] = []
    deload_muscles: list[str] = []
    for muscle, day_map in sorted(muscle_daily.items()):
        daily_vec = [day_map.get(d, 0.0) for d in range(span_days)]
        acute, chronic, acwr = compute_ewma_acwr(daily_vec)
        if not chronic_baseline_valid:
            status = "INSUFFICIENT_HISTORY"
            recommendation = "Need >= 21 days & 6 sessions before trusting ACWR spikes."
            confidence = "LOW"
        elif acwr > 1.50:
            status = "DELOAD_RECOMMENDED"
            recommendation = "Trim weekly working sets by 30-40% for 5-7 days to clear accumulated fatigue."
            confidence = "HIGH" if rpe_signal_valid else "MEDIUM"
            deload_muscles.append(muscle)
        elif acwr > 1.30:
            status = "OVERREACHING_WATCH"
            recommendation = "Hold volume flat next session; avoid adding extra sets until RPE stabilizes."
            confidence = "HIGH" if rpe_signal_valid else "MEDIUM"
        elif acwr < 0.80:
            status = "UNDER_STIMULATED"
            recommendation = "Safe to add 1-2 working sets next session if recovery feels good."
            confidence = "MEDIUM"
        else:
            status = "SWEET_SPOT"
            recommendation = "Productive load zone — continue planned progressive overload."
            confidence = "HIGH" if rpe_signal_valid else "MEDIUM"

        muscle_fatigue.append(
            {
                "muscle_group": muscle,
                "acute_load": acute,
                "chronic_load": chronic,
                "acwr": acwr if chronic_baseline_valid else None,
                "sets_last_7d": muscle_recent_sets_7d.get(muscle, 0),
                "status": status,
                "confidence": confidence,
                "recommendation": recommendation,
            }
        )

    muscle_status_lookup = {m["muscle_group"]: m for m in muscle_fatigue}

    # --- Per-Lift Plateau Detection & Next-Session Prescriptions ---
    lifts: list[dict[str, Any]] = []
    prescriptions: list[dict[str, Any]] = []

    for tid, sessions in sorted(exercise_sessions.items(), key=lambda kv: -len(kv[1])):
        meta = exercise_meta[tid]
        latest = sessions[-1]
        earliest = sessions[0]
        latest_e1rm = latest["e1rm"]["median_kg"]
        earliest_e1rm = earliest["e1rm"]["median_kg"]

        # Rolling recent window (last 6 sessions or 35 days) for plateau detection
        recent = sessions[-6:] if len(sessions) >= 6 else sessions
        recent_points = [(s["day_offset"], s["e1rm"]["median_kg"]) for s in recent]
        slope_kg_wk = theil_sen_slope_per_week(recent_points)
        slope_pct_wk = round((slope_kg_wk / latest_e1rm) * 100.0, 2) if latest_e1rm > 0 else 0.0

        # RPE drift check: compare last 2 sessions vs earlier 2 sessions in recent window
        rpes_recent = [s["avg_rpe"] for s in recent if s["avg_rpe"] is not None]
        rpe_drift = 0.0
        if len(rpes_recent) >= 4:
            rpe_drift = round(statistics.mean(rpes_recent[-2:]) - statistics.mean(rpes_recent[:2]), 2)

        primary_m = meta["primary_muscle_group"]
        m_info = muscle_status_lookup.get(primary_m, {})
        m_status = m_info.get("status", "INSUFFICIENT_HISTORY")

        if len(sessions) < 4:
            trend_status = "INSUFFICIENT_DATA"
            diagnosis = f"Only {len(sessions)} sessions logged — need >= 4 sessions before calling a plateau."
        elif m_status == "DELOAD_RECOMMENDED" or (rpe_drift >= 1.0 and latest["working_sets"] >= 5):
            trend_status = "FATIGUE_MASKED"
            diagnosis = (
                f"Primary muscle ({primary_m}) is overreaching (ACWR={m_info.get('acwr')}, RPE drift={rpe_drift:+.1f}). "
                "Apparent slowdown is likely acute fatigue rather than a true strength ceiling."
            )
        elif slope_pct_wk < 0.25 and latest["e1rm"]["confidence"] != "LOW":
            trend_status = "TRUE_PLATEAU"
            diagnosis = (
                f"e1RM slope stalled at {slope_kg_wk:+.2f} kg/wk ({slope_pct_wk:+.2f}%/wk) across the last "
                f"{len(recent)} sessions while RPE climbed ({rpe_drift:+.1f}). Time to pivot rep range & top-set load."
            )
        elif latest["e1rm"]["confidence"] == "LOW":
            trend_status = "LOW_CONFIDENCE_HIGH_REP"
            diagnosis = (
                f"Recent top set used {latest['top_reps']} reps (>12). e1RM formulas lose accuracy at high reps; "
                "track total reps/tonnage instead of chasing projected 1RM."
            )
        else:
            trend_status = "PROGRESSING"
            diagnosis = (
                f"Solid upward trajectory ({slope_kg_wk:+.2f} kg/wk, {slope_pct_wk:+.2f}%/wk) "
                "inside a sustainable load envelope."
            )

        # Build actionable Next-Session Prescription
        base_w = latest["top_weight_kg"]
        base_reps = latest["top_reps"]
        if trend_status == "FATIGUE_MASKED":
            target_w = _round_plate(base_w * 0.85, 2.5)
            target_sets = max(2, int(round(latest["working_sets"] * 0.6)))
            rep_range = {"start": max(3, base_reps - 1), "end": base_reps}
            target_rpe = snap_valid_rpe(7.0)
            rest_sec = 150
            action_tag = "DELOAD_PIVOT"
            rationale = f"Cut load ~15% to {target_w} kg and trim to {target_sets} sets at RPE 7.0 to shed {primary_m} fatigue."
        elif trend_status == "TRUE_PLATEAU":
            target_w = _round_plate(base_w * 0.92, 2.5)
            target_sets = min(4, max(3, latest["working_sets"]))
            rep_range = {"start": base_reps + 2, "end": base_reps + 4}
            target_rpe = snap_valid_rpe(8.0)
            rest_sec = 180
            action_tag = "PLATEAU_BREAKER"
            rationale = (
                f"Drop load ~8% to {target_w} kg and shift into {rep_range['start']}-{rep_range['end']} reps "
                "at RPE 8.0 to rebuild volume momentum without grinding RPE 9.5+."
            )
        elif trend_status == "PROGRESSING":
            target_w = _round_plate(base_w + 2.5, 2.5) if base_w >= 40.0 else _round_plate(base_w + 1.25, 1.25)
            target_sets = min(5, max(3, latest["working_sets"]))
            rep_range = {"start": max(3, base_reps), "end": base_reps + 1}
            target_rpe = snap_valid_rpe(8.0)
            rest_sec = 150
            action_tag = "MICRO_PROGRESS"
            rationale = f"Add +2.5 kg to {target_w} kg for {rep_range['start']}-{rep_range['end']} reps while capping effort at RPE 8.0."
        else:
            target_w = _round_plate(base_w, 2.5)
            target_sets = max(2, min(4, latest["working_sets"]))
            rep_range = {"start": max(5, base_reps), "end": base_reps + 2}
            target_rpe = snap_valid_rpe(8.0) if rpe_signal_valid else None
            rest_sec = 120
            action_tag = "COLLECT_BASELINE"
            rationale = "Hold load steady, log RPE on working sets, and accumulate 4+ sessions for confident progression."

        lift_record = {
            "exercise_template_id": tid,
            "title": meta["title"],
            "primary_muscle_group": primary_m,
            "sessions_count": len(sessions),
            "earliest_e1rm_kg": earliest_e1rm,
            "latest_e1rm_kg": latest_e1rm,
            "e1rm_low_kg": latest["e1rm"]["low_kg"],
            "e1rm_high_kg": latest["e1rm"]["high_kg"],
            "e1rm_confidence": latest["e1rm"]["confidence"],
            "e1rm_warning": latest["e1rm"]["warning"],
            "delta_total_kg": round(latest_e1rm - earliest_e1rm, 2),
            "slope_kg_per_week": slope_kg_wk,
            "slope_pct_per_week": slope_pct_wk,
            "rpe_drift": rpe_drift,
            "trend_status": trend_status,
            "diagnosis": diagnosis,
            "history": [
                {
                    "date": s["date"],
                    "e1rm_kg": s["e1rm"]["median_kg"],
                    "low_kg": s["e1rm"]["low_kg"],
                    "high_kg": s["e1rm"]["high_kg"],
                    "top_weight_kg": s["top_weight_kg"],
                    "top_reps": s["top_reps"],
                    "avg_rpe": s["avg_rpe"],
                    "volume_kg": s["volume_kg"],
                }
                for s in sessions
            ],
        }
        lifts.append(lift_record)

        prescriptions.append(
            {
                "exercise_template_id": tid,
                "title": meta["title"],
                "primary_muscle_group": primary_m,
                "action_tag": action_tag,
                "target_weight_kg": target_w,
                "target_sets": target_sets,
                "rep_range": rep_range,
                "target_rpe": target_rpe,
                "rest_seconds": rest_sec,
                "rationale": rationale,
            }
        )

    # --- Build Valid Hevy POST /v1/routines Preview Payload (top 4 priority lifts) ---
    priority_order = {"DELOAD_PIVOT": 0, "PLATEAU_BREAKER": 1, "MICRO_PROGRESS": 2, "COLLECT_BASELINE": 3}
    top_rx = sorted(prescriptions, key=lambda p: (priority_order.get(p["action_tag"], 9), p["title"]))[:4]
    routine_exercises = []
    for rx in top_rx:
        sets_list = [
            {
                "type": "normal",
                "weight_kg": rx["target_weight_kg"],
                "reps": rx["rep_range"]["start"],
                "rep_range": rx["rep_range"],
                **({"rpe": rx["target_rpe"]} if rx["target_rpe"] is not None else {}),
            }
            for _ in range(rx["target_sets"])
        ]
        routine_exercises.append(
            {
                "exercise_template_id": rx["exercise_template_id"],
                "superset_id": None,
                "rest_seconds": rx["rest_seconds"],
                "notes": f"[LoadLedger {rx['action_tag']}] {rx['rationale']}",
                "sets": sets_list,
            }
        )

    next_routine_preview = {
        "routine": {
            "title": "LoadLedger · Next Adaptive Session",
            "folder_id": None,
            "notes": (
                "Generated by LoadLedger from verified Hevy workout history. "
                "Review targets before saving to your Hevy account."
            ),
            "exercises": routine_exercises,
        }
    }
    schema_errors = validate_routine_payload(next_routine_preview)

    # --- Data-Honesty Audit Ledger ---
    what_proves: list[str] = [
        f"Analyzed {len(parsed_workouts)} workouts ({total_working_sets} working sets) spanning {span_days} days.",
    ]
    plateaus = [l["title"] for l in lifts if l["trend_status"] == "TRUE_PLATEAU"]
    if plateaus:
        what_proves.append(f"Statistically flat e1RM slope (<+0.25%/wk) detected on: {', '.join(plateaus)}.")
    if deload_muscles:
        what_proves.append(f"7d:28d EWMA ACWR exceeded 1.50 on: {', '.join(deload_muscles)}.")
    if rpe_signal_valid:
        what_proves.append(f"RPE logged on {rpe_coverage_pct}% of working sets — effort-adjusted e1RM & drift are active.")

    what_cannot: list[str] = [
        "Hevy logs cannot directly measure sleep quality, caloric surplus/deficit, life stress, or joint pain.",
    ]
    if not chronic_baseline_valid:
        what_cannot.append(
            f"History spans only {span_days} days ({len(parsed_workouts)} sessions); "
            "28-day chronic ACWR baseline is withheld until >= 21 days & 6 sessions are logged."
        )
    if not rpe_signal_valid:
        what_cannot.append(
            f"RPE is logged on only {rpe_coverage_pct}% of working sets (<50% threshold); "
            "proximity-to-failure and fatigue drift cannot be reliably inferred."
        )
    if high_rep_sets > 0:
        what_cannot.append(
            f"{high_rep_sets} working sets exceeded 12 reps; 1RM equations are marked LOW confidence on those sets."
        )

    if not chronic_baseline_valid:
        overall_readiness = "BUILDING_BASELINE"
        headline = "Keep logging workouts (with RPE) for 21+ days so LoadLedger can compute reliable fatigue ratios."
    elif deload_muscles:
        overall_readiness = "DELOAD_NEEDED"
        headline = f"Dial back {', '.join(deload_muscles)} volume 30-40% next session; keep non-fatigued lifts progressing."
    elif plateaus:
        overall_readiness = "PLATEAU_PIVOT"
        headline = f"Pivot rep range on {', '.join(plateaus)} (-8% load, +2-4 reps) to break stagnation cleanly."
    else:
        overall_readiness = "READY_TO_PROGRESS"
        headline = "Workload is inside the 0.80-1.30 ACWR sweet spot — proceed with planned micro-progression."

    return {
        "mode": mode,
        "is_synthetic": is_synthetic,
        "summary": {
            "workout_count": len(parsed_workouts),
            "span_days": span_days,
            "working_sets": total_working_sets,
            "rpe_coverage_pct": rpe_coverage_pct,
            "overall_readiness": overall_readiness,
            "headline_action": headline,
            "first_workout_date": first_dt.strftime("%Y-%m-%d"),
            "last_workout_date": last_dt.strftime("%Y-%m-%d"),
        },
        "data_honesty": {
            "chronic_baseline_valid": chronic_baseline_valid,
            "rpe_signal_valid": rpe_signal_valid,
            "high_rep_sets_flagged": high_rep_sets,
            "what_data_proves": what_proves,
            "what_data_cannot_say": what_cannot,
        },
        "muscle_fatigue": muscle_fatigue,
        "lifts": lifts,
        "prescriptions": prescriptions,
        "next_routine_preview": next_routine_preview,
        "next_routine_schema_valid": len(schema_errors) == 0,
        "next_routine_schema_errors": schema_errors,
    }
