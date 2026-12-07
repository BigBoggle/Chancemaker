import sys
import json

from pathlib import Path
from flask import Flask, render_template, request, abort
from database.race_db_model import db, Race
from database.race_db import RaceDB

from scraping.fetch import fetch, parse_date
from model.pipeline import race_to_db

ROOT = Path(__file__).resolve().parent.parent

race_db = RaceDB()


def create_app(db_uri="sqlite:///race_data.db"):
    app = Flask(
        __name__,
        template_folder=str(ROOT / "templates"),
        static_folder=str(ROOT / "static"),
        instance_path=str(ROOT / "instance"),
    )

    app.config["SQLALCHEMY_DATABASE_URI"] = db_uri
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)

    with app.app_context():
        db.create_all()

        # Initalize the App Database
        @app.route("/")
        def index():
            return render_template("index.html")

        @app.route("/db")
        def test_db():
            from sqlalchemy import inspect, func

            tables = inspect(db.engine).get_table_names()
            counts = {
                "races": db.session.scalar(db.select(func.count()).select_from(Race)),
            }
            return {"database_connected": True, "tables": tables, "counts": counts}

        @app.route("/races")
        def list_races():
            try:
                return race_db.list_races(
                    track=request.args.get("track"),
                    race_date=request.args.get("date"),
                )
            except ValueError as e:
                return {"error": str(e)}, 400

        @app.route("/races/<int:race_id>")
        def get_race(race_id):
            race = race_db.get_race(race_id)
            if race is None:
                abort(404)
            return race

        @app.route("/fetch/<date_text>", methods=["POST"])
        def fetch_day(date_text):
            try:
                day = parse_date(date_text)
            except ValueError:
                return {"error": "Invalid race date"}, 400
            try:
                return import_day(day)
            except ValueError as e:
                return {"error": str(e)}, 400
            except Exception as e:
                app.logger.exception(
                    "fetch failed for %s", date_text
                )  # full traceback in terminal
                return {"error": f"{type(e).__name__}: {e}"}, 500

        # This allows us another domain on the website to have / be the homepage and
        # /view be either date or track whichever selected
        @app.route("/view")
        def view_races():
            return render_template(
                "races_view.html",
                selected_date=request.args.get("date"),
                selected_track=request.args.get("track"),
            )

    return app


def import_day(day):
    """Fetch data -> score it -> import into the database."""
    card = fetch(day, get_chart=False)
    if card is None:
        raise ValueError(f"no usable program for {day.isoformat()}")

    db_races, skipped = [], []
    for race in card["races"]:
        try:
            db_race, _warnings = race_to_db(race)
        except ValueError as exc:
            skipped.append({"race": race.get("race_number"), "reason": str(exc)})
            continue
        db_races.append(db_race)

    race_db.import_json(db_races)
    return {"date": day.isoformat(), "imported": len(db_races), "skipped": skipped}


# Main Application
if __name__ == "__main__":

    app = create_app()

    # Make this less hacky
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        with app.app_context():
            if Path(arg).is_file():  # old behaviour: load a JSON file
                with open(arg, encoding="utf-8") as f:
                    races = race_db.import_json(json.load(f))
                print(f"Imported {len(races)} race(s).")
            else:  # new: treat it as a race date
                try:
                    print(import_day(parse_date(arg)))
                except ValueError as e:
                    sys.exit(str(e))

    app.run(host="0.0.0.0")
