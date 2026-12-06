#!/usr/bin/env python3
"""
Download a Keeneland race day's PDFs by date and turn the program into JSON.

Usage:
    python src/scraping/fetch.py                  # asks for the date
    python src/scraping/fetch.py 10/16/2026       # or 10-16-26, or 2026-10-16
    python src/scraping/fetch.py 10/16/26 --out some/folder --no-chart

What it does, for one race date:
  1. Downloads the race-day program (it contains the past-performance pages):
       https://www.keeneland.com/files/programs/M-D-YY-kee-online-programpdf.pdf
     Month and day are NOT zero-padded here: October 9, 2026 -> 10-9-26.

  2. Downloads the Equibase result chart for the same card (the page the program's
     QR codes link to). It only exists after the races have been run:
       https://tvg.equibase.com/static/chart/pdf/KEEMMDDYYUSA.pdf
     Here month and day ARE zero-padded: October 9, 2026 -> KEE100926USA.

  3. Parses the program with pdf_reading.parse_pdf, checks the result with
     check_parser.check_card, and writes the essentials as JSON.

Files go to tempdir/<YYYY-MM-DD>

Output is intended to be passed as a JSON object to the handicapping engine directly so the program doesn't store unneccessary files.

TODO: Setup tempfiles so the pdfs get deleted after scraping.
TODO: Pass json object to database directly rather than saving it locally.
    program.pdf, chart.pdf,
    card.json             the whole day, essentials only (see pdf_reading.slim_card)
    race1.json, ...       one race each, the input pp_json_to_handicap.py expects
    check.json            the check findings

Needs the "requests" package (pip install requests).
Exit code: 0 if the program was downloaded, parsed and passed the checks; 1 otherwise.
"""

from __future__ import annotations
import argparse
import datetime as dt
import json
import re
import sys
import tempfile
import os
import requests

from pathlib import Path
from scraping import check_parser, pdf_reading

# Make the other scraper files importable however this script is started (they sit in
# the same folder, which is not an installed package).
sys.path.insert(0, str(Path(__file__).resolve().parent))


# Where the PDFs live. {m}, {d}, {yy} are filled in by program_url / chart_url.
PROGRAM_URL = (
    "https://www.keeneland.com/files/programs/{m}-{d}-{yy}-kee-online-programpdf.pdf"
)

CHART_URL = "https://tvg.equibase.com/static/chart/pdf/KEE{m:02d}{d:02d}{yy}USA.pdf"


DEFAULT_OUT = Path(__file__).resolve().parent / "downloads"


# A plain, generic client name; nothing identifying about the user is sent.
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; race-program-fetcher)"}
TIMEOUT = 60  # seconds


# Turn the date the user typed into a date object (accepts several formats)
def parse_date(text):
    """'10/16/2026', '10/16/26', '10-16-26', '2026-10-16' -> datetime.date."""
    t = text.strip()

    # Year first: 2026-10-16
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    # Month first: 10/16/2026, 10-16-26 (a two-digit year means 20xx)
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{2}|\d{4})", t)
    if m:
        year = int(m.group(3))
        year += 2000 if year < 100 else 0
        return dt.date(year, int(m.group(1)), int(m.group(2)))

    raise ValueError(f"unrecognised date {text!r}; use MM/DD/YYYY, e.g. 10/16/2026")


# Build the Keeneland program URL for a date
def program_url(day):
    """Keeneland program: no zero padding (10-9-26)."""
    return PROGRAM_URL.format(m=day.month, d=day.day, yy=f"{day.year % 100:02d}")


# Build the Equibase result-chart URL for a date
def chart_url(day):
    """Equibase chart: zero-padded (KEE100926USA)."""
    return CHART_URL.format(m=day.month, d=day.day, yy=f"{day.year % 100:02d}")


# Download one PDF and save it to a temp directory, refusing anything that is not really a PDF
def download_pdf(url, dest):
    """Download url to dest if it really is a PDF. Returns (ok, message)."""
    dest = Path(dest)

    # Network errors (no connection, timeout) become a message instead of a crash
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as exc:
        return None, f"request failed: {exc}"
    if resp.status_code != 200:
        return None, f"HTTP {resp.status_code} (not published, or no racing that day?)"

    # Some sites answer a missing file with an HTML page and status 200; a PDF starts
    # with "%PDF".
    if not resp.content.startswith(b"%PDF"):
        kind = resp.headers.get("Content-Type", "unknown type")
        return None, f"response is not a PDF ({kind}, {len(resp.content)} bytes)"

    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=dest.parent, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(resp.content)
        os.replace(tmp_name, dest)
    except OSError as exc:
        Path(tmp_name).unlink(missing_ok=True)
        return None, f"could not write {dest}: {exc}"
    return True, f"saved {dest} ({len(resp.content) / 1e6:.1f} MB)"


# Save data as pretty-printed JSON (UTF-8, so names like "Señor" stay readable)
# TODO: Have this create a JSON object we can read into the handicapper, then the DB.
def write_json(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


# The whole job for one race date: download, parse, check, save.
# Returns True when the program was parsed and no check FAILed.
def fetch(day, get_chart=True):
    # folder = Path(out_root) / day.isoformat()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        print(f"Race date {day:%A %B %d, %Y} -> {folder}")

        # Result chart (optional, and only published after the races are run)
        if get_chart:
            url = chart_url(day)
            ok_chart, msg = download_pdf(url, folder / "chart.pdf")
            print(f"  chart:   {url}\n           {msg}")
            if not ok_chart and day >= dt.date.today():
                print("           (charts are only published after the races are run)")

        # Program (required: without it there is nothing to parse)
        url = program_url(day)
        ok_prog, msg = download_pdf(url, folder / "program.pdf")
        print(f"  program: {url}\n           {msg}")
        if not ok_prog:
            print(
                "           (Keeneland only races in April and October; "
                "programs appear a few days ahead)"
            )
            return None

        try:
            card = pdf_reading.parse_pdf(folder / "program.pdf")
        except Exception as exc:
            print(f"  parse:   FAILED -- parse_pdf crashed: {exc!r}")
            return None

        try:
            rep = check_parser.check_card(card, folder / "program.pdf")
        except Exception as exc:
            print(f"  check:  FAILED -- check_card crashed: {exc!r}")
            return None

        check_parser.print_report(rep, card, verbose_info=False)
        if rep.count("FAIL"):
            return None

        # Returns JSON Object to be parsed by handicapping engine
        print("full card race keys:", sorted(card["races"][0].keys()))
        print("full card horse keys:", sorted(card["races"][0]["horses"][0].keys()))
        print(
            "slim card horse keys:",
            sorted(pdf_reading.slim_card(card)["races"][0]["horses"][0].keys()),
        )
        return pdf_reading.slim_card(card)


# Command line: read the arguments, ask for the date if none was given, run fetch()
def main(argv=None):

    # Arguments
    ap = argparse.ArgumentParser(
        description="Download a Keeneland race day's program and chart by date."
    )
    ap.add_argument(
        "date", nargs="?", help="race date, e.g. 10/16/2026 (asked for if omitted)"
    )
    ap.add_argument(
        "--out", default=str(DEFAULT_OUT), help=f"output folder (default {DEFAULT_OUT})"
    )
    ap.add_argument(
        "--no-chart", action="store_true", help="skip the Equibase result chart"
    )
    args = ap.parse_args(argv)

    # # Date, then the actual work; the exit code is 0 on success, 1 otherwise
    text = args.date or input("Race date (MM/DD/YYYY): ")
    try:
        day = parse_date(text)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    # return 0 if fetch(day, args.out, get_chart=not args.no_chart) else 1

    try:
        card = fetch(day, get_chart=not args.no_chart)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Parsed {len(card['races'])} races")
    return 0


if __name__ == "__main__":
    sys.exit(main())
