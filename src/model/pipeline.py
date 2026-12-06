# pipeline.py
# Helpers to pipeline fetched data to the database
import datetime as dt

from model.pp_json_to_handicap import convert_race
from model.handicap import analyze, win_probabilities

TRACK_LOCATIONS = {"Keeneland": "Lexington KY"}
STYLE_NAMES = {
    "E": "Front Runner",
    "E/P": "Stalker",
    "P": "Presser",
    "S": "Closer",
}


def season_of(date_text):
    """'2026-10-16' -> 'Fall' (meteorological seasons)."""
    month = dt.date.fromisoformat(date_text).month
    if month in (3, 4, 5):
        return "Spring"
    if month in (6, 7, 8):
        return "Summer"
    if month in (9, 10, 11):
        return "Fall"
    return "Winter"


def race_to_db(race, version="v8"):
    """Score one slim race; return it in the handicap_output.jsonc layout (plain dict)."""
    race = dict(race, horses=[h for h in race["horses"] if not h.get("also_eligible")])
    engine, warnings = convert_race(race)  # ValueError if distance/horses missing
    jockeys = {h["name"]: h.get("jockey") for h in race["horses"]}

    picks, conf = {}, None
    if any(not h.get("scratched") for h in engine["horses"]):
        _kind, res, conf = analyze(engine, version)
        probs = win_probabilities([r[1] for r in res])
        picks = {r[0]: (rank, r[1], p) for rank, (r, p) in enumerate(zip(res, probs), 1)}

    participants = []
    for h in engine["horses"]:
        rank, score, prob = picks.get(h["name"], (None, None, None))
        participants.append(
            {
                "horse_name": h["name"],
                "horse_trainer": h.get("trainer"),
                "race_jockey": jockeys.get(h["name"]) or "Unknown",
                "horse_description": "",
                "race_horse_running_style": STYLE_NAMES.get(h.get("style")),
                "race_horse_program_number": h.get("pp"),
                "race_horse_morning_line_number": h.get("pl"),
                "race_horse_speed_figures": h.get("avgspd"),
                "race_horse_distance_figures": [],
                "race_horse_class": h.get("primepower"),
                "race_horse_pace": {
                    "early_pace": h.get("ep1"),
                    "late_pace": h.get("lp"),
                },
                "race_scratched": bool(h.get("scratched")),
                "model_predicted_rank": rank,
                "model_is_predicted_winner": None if rank is None else rank == 1,
                "model_score": None if score is None else round(float(score), 1),
                "model_win_probability": None if prob is None else round(prob, 4),
                "model_confidence_score": conf["score"] if rank else None,
                "model_confidence_label": conf["label"] if rank else None,
            }
        )

    db_race = {
        "race_name": race["name"],
        "race_season": season_of(race["date"]),
        "race_date": race["date"],
        "track_location": TRACK_LOCATIONS.get(race["track"], ""),
        "track_name": race["track"],
        "race_distance_furlongs": engine["distance_f"],
        "race_track_surface": engine["surface"],
        "race_participants": participants,
    }

    return db_race, warnings
