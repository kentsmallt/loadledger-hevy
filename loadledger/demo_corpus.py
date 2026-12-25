"""Deterministic, explicitly labeled SYNTHETIC Hevy workout datasets for DEMO_REPLAY mode.

Every workout and exercise template conforms strictly to Hevy API v1 snake_case schemas.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

SYNTHETIC_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "79D0BB3A",
        "title": "Bench Press (Barbell)",
        "type": "weight_reps",
        "primary_muscle_group": "chest",
        "secondary_muscle_groups": ["triceps", "shoulders"],
        "is_custom": False,
    },
    {
        "id": "D04AC939",
        "title": "Squat (Barbell)",
        "type": "weight_reps",
        "primary_muscle_group": "quadriceps",
        "secondary_muscle_groups": ["glutes", "hamstrings"],
        "is_custom": False,
    },
    {
        "id": "C6272009",
        "title": "Deadlift (Barbell)",
        "type": "weight_reps",
        "primary_muscle_group": "hamstrings",
        "secondary_muscle_groups": ["glutes", "lower_back", "upper_back"],
        "is_custom": False,
    },
    {
        "id": "7B8D84E8",
        "title": "Overhead Press (Barbell)",
        "type": "weight_reps",
        "primary_muscle_group": "shoulders",
        "secondary_muscle_groups": ["triceps"],
        "is_custom": False,
    },
    {
        "id": "55E6546F",
        "title": "Bent Over Row (Barbell)",
        "type": "weight_reps",
        "primary_muscle_group": "upper_back",
        "secondary_muscle_groups": ["biceps", "lats"],
        "is_custom": False,
    },
    {
        "id": "37FCC2BB",
        "title": "Romanian Deadlift (Barbell)",
        "type": "weight_reps",
        "primary_muscle_group": "hamstrings",
        "secondary_muscle_groups": ["glutes"],
        "is_custom": False,
    },
    {
        "id": "A5AC6449",
        "title": "Incline Dumbbell Press",
        "type": "weight_reps",
        "primary_muscle_group": "chest",
        "secondary_muscle_groups": ["shoulders", "triceps"],
        "is_custom": False,
    },
    {
        "id": "1B2B1E7C",
        "title": "Pull Up",
        "type": "weight_reps",
        "primary_muscle_group": "lats",
        "secondary_muscle_groups": ["biceps", "upper_back"],
        "is_custom": False,
    },
]


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_synthetic_16_week_corpus(reference_date: datetime | None = None) -> dict[str, Any]:
    """Build a deterministic 16-week (48-workout) synthetic lifter corpus.

    Narrative arc embedded in the numbers:
    - Weeks 1-6 (Hypertrophy Accumulation): clean progressive overload across all lifts.
    - Weeks 7-11 (Strength Transition): Squat & Deadlift keep progressing; Bench Press hits a
      genuine strength plateau (~85 kg x 5 stalling at RPE 9.0-9.5).
    - Weeks 12-15 (Quad Overreach): Lifter adds aggressive Squat volume (+45% acute jump) ->
      triggers quadriceps ACWR > 1.50 DELOAD_RECOMMENDED + RPE drift warning.
    - Week 16 (Current Decision Point): Actionable next-session prescriptions generated.
    """
    end_ref = reference_date or datetime(2026, 12, 26, 9, 0, tzinfo=timezone.utc)
    start_day = end_ref - timedelta(days=111)  # 16 weeks = 112 days
    workouts: list[dict[str, Any]] = []
    workout_num = 1

    for week in range(16):
        # 3 sessions per week: Mon (Push/Bench), Wed (Lower/Squat), Fri (Pull/Deadlift)
        week_start = start_day + timedelta(days=week * 7)

        # --- Session A: Upper Push (Bench + OHP + Incline DB) ---
        push_dt = week_start
        # Bench progresses W1-W6 (75 -> 85kg), then plateaus W7-W16 around 85kg with rising RPE
        if week < 6:
            bench_w = 75.0 + week * 2.0
            bench_reps = 6 if week < 3 else 5
            bench_rpe = 7.5 if week < 3 else 8.0
        else:
            bench_w = 85.0 + (0.0 if week % 2 == 0 else 0.0)
            bench_reps = 5 if week < 13 else 4
            bench_rpe = 8.5 if week < 10 else (9.0 if week < 14 else 9.5)

        ohp_w = 45.0 + min(week, 14) * 1.0
        incline_w = 24.0 + min(week, 10) * 1.0

        workouts.append(
            {
                "id": f"syn-w{workout_num:03d}",
                "title": f"Block {(week // 4) + 1} · Upper Push",
                "description": "Synthetic DEMO_REPLAY workout",
                "start_time": _iso(push_dt),
                "end_time": _iso(push_dt + timedelta(minutes=62)),
                "exercises": [
                    {
                        "index": 0,
                        "title": "Bench Press (Barbell)",
                        "exercise_template_id": "79D0BB3A",
                        "supersets_id": None,
                        "notes": "Paused reps on top set" if week >= 8 else "",
                        "sets": [
                            {"index": 0, "type": "warmup", "weight_kg": 40.0, "reps": 10, "rpe": None},
                            {"index": 1, "type": "warmup", "weight_kg": 60.0, "reps": 5, "rpe": None},
                            {"index": 2, "type": "normal", "weight_kg": bench_w, "reps": bench_reps, "rpe": bench_rpe},
                            {"index": 3, "type": "normal", "weight_kg": bench_w, "reps": bench_reps, "rpe": min(10.0, bench_rpe + 0.5)},
                            {"index": 4, "type": "normal", "weight_kg": bench_w - 2.5, "reps": bench_reps, "rpe": bench_rpe},
                            {"index": 5, "type": "normal", "weight_kg": bench_w - 2.5, "reps": bench_reps, "rpe": min(10.0, bench_rpe + 0.5)},
                        ],
                    },
                    {
                        "index": 1,
                        "title": "Overhead Press (Barbell)",
                        "exercise_template_id": "7B8D84E8",
                        "supersets_id": None,
                        "notes": "",
                        "sets": [
                            {"index": 0, "type": "normal", "weight_kg": ohp_w, "reps": 6, "rpe": 8.0},
                            {"index": 1, "type": "normal", "weight_kg": ohp_w, "reps": 6, "rpe": 8.0},
                            {"index": 2, "type": "normal", "weight_kg": ohp_w, "reps": 6, "rpe": 8.5},
                        ],
                    },
                    {
                        "index": 2,
                        "title": "Incline Dumbbell Press",
                        "exercise_template_id": "A5AC6449",
                        "supersets_id": None,
                        "notes": "",
                        "sets": [
                            {"index": 0, "type": "normal", "weight_kg": incline_w, "reps": 10, "rpe": 8.0},
                            {"index": 1, "type": "normal", "weight_kg": incline_w, "reps": 10, "rpe": 8.5},
                            {"index": 2, "type": "normal", "weight_kg": incline_w, "reps": 9, "rpe": 9.0},
                        ],
                    },
                ],
            }
        )
        workout_num += 1

        # --- Session B: Lower Squat Focus (Squat + RDL) ---
        squat_dt = week_start + timedelta(days=2)
        squat_w = 100.0 + week * 2.5 if week < 14 else 135.0
        # Weeks 14-15 spike squat sets & RPE to trigger realistic quad ACWR overreach
        squat_working_sets = 4 if week < 14 else 9
        squat_rpe = 7.5 if week < 10 else (8.0 if week < 14 else 9.5)
        squat_sets = [{"index": 0, "type": "warmup", "weight_kg": 60.0, "reps": 8, "rpe": None}]
        for s_i in range(squat_working_sets):
            squat_sets.append(
                {
                    "index": s_i + 1,
                    "type": "normal",
                    "weight_kg": squat_w,
                    "reps": 5,
                    "rpe": min(10.0, squat_rpe + (0.5 if s_i >= squat_working_sets - 2 else 0.0)),
                }
            )
        rdl_w = 80.0 + week * 1.5
        workouts.append(
            {
                "id": f"syn-w{workout_num:03d}",
                "title": f"Block {(week // 4) + 1} · Lower Squat",
                "description": "Synthetic DEMO_REPLAY workout",
                "start_time": _iso(squat_dt),
                "end_time": _iso(squat_dt + timedelta(minutes=68)),
                "exercises": [
                    {
                        "index": 0,
                        "title": "Squat (Barbell)",
                        "exercise_template_id": "D04AC939",
                        "supersets_id": None,
                        "notes": "High-volume push block" if week >= 14 else "",
                        "sets": squat_sets,
                    },
                    {
                        "index": 1,
                        "title": "Romanian Deadlift (Barbell)",
                        "exercise_template_id": "37FCC2BB",
                        "supersets_id": None,
                        "notes": "",
                        "sets": [
                            {"index": 0, "type": "normal", "weight_kg": rdl_w, "reps": 8, "rpe": 7.5},
                            {"index": 1, "type": "normal", "weight_kg": rdl_w, "reps": 8, "rpe": 8.0},
                            {"index": 2, "type": "normal", "weight_kg": rdl_w, "reps": 8, "rpe": 8.0},
                        ],
                    },
                ],
            }
        )
        workout_num += 1

        # --- Session C: Pull & Posterior Chain (Deadlift + Barbell Row + Pull Up) ---
        pull_dt = week_start + timedelta(days=4)
        dl_w = 120.0 + week * 2.5
        row_w = 65.0 + week * 1.25
        # Add an intentional high-rep Pull Up set (16 reps) to showcase rep-range e1RM honesty warning
        pullup_reps = 15 if week >= 12 else 10
        workouts.append(
            {
                "id": f"syn-w{workout_num:03d}",
                "title": f"Block {(week // 4) + 1} · Pull & Hinge",
                "description": "Synthetic DEMO_REPLAY workout",
                "start_time": _iso(pull_dt),
                "end_time": _iso(pull_dt + timedelta(minutes=60)),
                "exercises": [
                    {
                        "index": 0,
                        "title": "Deadlift (Barbell)",
                        "exercise_template_id": "C6272009",
                        "supersets_id": None,
                        "notes": "",
                        "sets": [
                            {"index": 0, "type": "warmup", "weight_kg": 70.0, "reps": 6, "rpe": None},
                            {"index": 1, "type": "normal", "weight_kg": dl_w, "reps": 5, "rpe": 8.0},
                            {"index": 2, "type": "normal", "weight_kg": dl_w, "reps": 5, "rpe": 8.5},
                            {"index": 3, "type": "normal", "weight_kg": dl_w - 5.0, "reps": 5, "rpe": 8.0},
                        ],
                    },
                    {
                        "index": 1,
                        "title": "Bent Over Row (Barbell)",
                        "exercise_template_id": "55E6546F",
                        "supersets_id": None,
                        "notes": "",
                        "sets": [
                            {"index": 0, "type": "normal", "weight_kg": row_w, "reps": 8, "rpe": 8.0},
                            {"index": 1, "type": "normal", "weight_kg": row_w, "reps": 8, "rpe": 8.0},
                            {"index": 2, "type": "normal", "weight_kg": row_w, "reps": 8, "rpe": 8.5},
                        ],
                    },
                    {
                        "index": 2,
                        "title": "Pull Up",
                        "exercise_template_id": "1B2B1E7C",
                        "supersets_id": None,
                        "notes": "High-rep bodyweight endurance",
                        "sets": [
                            {"index": 0, "type": "normal", "weight_kg": 75.0, "reps": pullup_reps, "rpe": 8.5},
                            {"index": 1, "type": "normal", "weight_kg": 75.0, "reps": pullup_reps, "rpe": 9.0},
                        ],
                    },
                ],
            }
        )
        workout_num += 1

        if week == 15:
            # Extra high-volume squat session on final day modeling classic acute overreach
            extra_dt = week_start + timedelta(days=5)
            workouts.append(
                {
                    "id": f"syn-w{workout_num:03d}",
                    "title": "Block 4 · Bonus Squat Overload",
                    "description": "Synthetic DEMO_REPLAY workout modeling acute volume spike",
                    "start_time": _iso(extra_dt),
                    "end_time": _iso(extra_dt + timedelta(minutes=55)),
                    "exercises": [
                        {
                            "index": 0,
                            "title": "Squat (Barbell)",
                            "exercise_template_id": "D04AC939",
                            "supersets_id": None,
                            "notes": "Pushed extra volume — quads felt cooked",
                            "sets": [
                                {"index": s_i, "type": "normal", "weight_kg": 135.0, "reps": 5, "rpe": 9.5}
                                for s_i in range(7)
                            ],
                        }
                    ],
                }
            )
            workout_num += 1

    return {
        "profile_id": "synthetic_16w_powerbuilding",
        "label": "DEMO_REPLAY · 16-Week Powerbuilding Corpus (Synthetic)",
        "is_synthetic": True,
        "notes": (
            "Synthetic 48-workout dataset modeling clean progressive overload, an authentic "
            "Bench Press plateau, a late-block Quadriceps acute volume spike, and high-rep Pull Ups."
        ),
        "templates": SYNTHETIC_TEMPLATES,
        "workouts": workouts,
    }


def build_sparse_novice_corpus(reference_date: datetime | None = None) -> dict[str, Any]:
    """Short 10-day history with NO RPE logged — demonstrates LoadLedger's Data-Honesty Guardrails."""
    end_ref = reference_date or datetime(2026, 12, 26, 9, 0, tzinfo=timezone.utc)
    workouts = []
    for i, day_offset in enumerate([9, 5, 1]):
        dt = end_ref - timedelta(days=day_offset)
        workouts.append(
            {
                "id": f"sparse-w{i+1:02d}",
                "title": f"Full Body Intro #{i+1}",
                "description": "Synthetic sparse profile without RPE",
                "start_time": _iso(dt),
                "end_time": _iso(dt + timedelta(minutes=45)),
                "exercises": [
                    {
                        "index": 0,
                        "title": "Bench Press (Barbell)",
                        "exercise_template_id": "79D0BB3A",
                        "supersets_id": None,
                        "notes": "",
                        "sets": [
                            {"index": 0, "type": "normal", "weight_kg": 50.0 + i * 2.5, "reps": 10, "rpe": None},
                            {"index": 1, "type": "normal", "weight_kg": 50.0 + i * 2.5, "reps": 10, "rpe": None},
                        ],
                    },
                    {
                        "index": 1,
                        "title": "Squat (Barbell)",
                        "exercise_template_id": "D04AC939",
                        "supersets_id": None,
                        "notes": "",
                        "sets": [
                            {"index": 0, "type": "normal", "weight_kg": 60.0 + i * 2.5, "reps": 15, "rpe": None},
                            {"index": 1, "type": "normal", "weight_kg": 60.0 + i * 2.5, "reps": 15, "rpe": None},
                        ],
                    },
                ],
            }
        )
    return {
        "profile_id": "synthetic_sparse_honesty_test",
        "label": "DEMO_REPLAY · 10-Day Sparse History (No RPE, Honesty Stress Test)",
        "is_synthetic": True,
        "notes": (
            "Deliberately sparse 3-session synthetic profile with missing RPE and 15-rep sets "
            "to verify LoadLedger refuses to fabricate chronic baselines or overconfident 1RM predictions."
        ),
        "templates": SYNTHETIC_TEMPLATES,
        "workouts": workouts,
    }
