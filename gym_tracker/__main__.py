"""Start the app with ``python -m gym_tracker``, or run one of its account tools."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

from flask import Flask

from . import APP_NAME, __version__, auth, backups, db, feed, google_auth, posts
from .demo_people import DEMO_PEOPLE, add_demo_people
from .web import create_app

DEFAULT_PORT = 8000  # not 5000, which macOS uses for AirPlay
LOOPBACK = ("127.0.0.1", "localhost", "::1")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m gym_tracker",
        description=f"Run {APP_NAME} in your browser.",
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="port to use (default: %(default)s)")
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="address to listen on (default: %(default)s, so only this computer can open it)",
    )
    parser.add_argument("--db", help="path to the database file (default: instance/gym.db)")
    parser.add_argument("--debug", action="store_true", help="reload when the code changes and show error details")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    tools = parser.add_argument_group("tools (each one runs and exits instead of starting the app)")
    actions = tools.add_mutually_exclusive_group()
    actions.add_argument(
        "--setup-google",
        action="store_true",
        help="save the Google sign-in client ID, secret and website address",
    )
    actions.add_argument(
        "--reset-password",
        metavar="USERNAME",
        help="set a new password for an account made before Google sign-in, so it can be moved over",
    )
    actions.add_argument(
        "--add-demo-people",
        action="store_true",
        help=f"add {len(DEMO_PEOPLE)} demo lifters who share their progress with every account",
    )
    actions.add_argument("--remove-demo-people", action="store_true", help="remove the demo lifters and their workouts")
    actions.add_argument("--reports", action="store_true", help="show the posts and comments people have reported")
    actions.add_argument(
        "--take-down", metavar="NUMBER", type=int, help="delete what a report is about, and finish with the report"
    )
    actions.add_argument(
        "--dismiss-report", metavar="NUMBER", type=int, help="finish with a report, leaving what it's about up"
    )
    actions.add_argument(
        "--owner",
        metavar="USERNAME",
        help="let this account see reports and backups on the website, instead of whoever could before",
    )
    actions.add_argument("--backup", action="store_true", help="copy the database into the backups folder now")
    actions.add_argument("--restore", metavar="FILE", help="put a copy back in place of the database")
    return parser


def make_owner(app: Flask, username: str) -> int:
    conn = db.connect(app.config["DATABASE"])
    try:
        user = db.find_user(conn, username)
        if user is None or user.is_demo:
            print(f"There's no account called {username}.", file=sys.stderr)
            return 1
        for name in db.usernames(conn):
            other = db.find_user(conn, name)
            if other is not None and other.is_owner and other.id != user.id:
                db.set_owner(conn, other.id, False)
        db.set_owner(conn, user.id, True)
    finally:
        conn.close()
    print(f"{user.username} runs the site now. Open the owner page from Account settings.")
    return 0


def back_up(app: Flask) -> int:
    try:
        made = backups.make(app.config["DATABASE"], date.today(), "by hand")
    except backups.BackupError as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Saved in {made.path}")
    return 0


def restore(app: Flask, file: str, ask: Optional[Callable[[str], str]] = None) -> int:
    source = Path(file)
    if not source.is_file():
        source = backups.folder(app.config["DATABASE"]) / file
    if not source.is_file():
        print(f"There's no file called {file}. These copies are here:", file=sys.stderr)
        for backup in backups.listed(app.config["DATABASE"]):
            print(f"  {backup.path.name}", file=sys.stderr)
        return 1
    print(f"This puts {source.name} in place of the database. Anything logged since then is lost.")
    if (ask or input)("Type yes to go ahead: ").strip().lower() != "yes":
        print("Nothing was changed.")
        return 1
    try:
        before = backups.restore(app.config["DATABASE"], source, date.today())
    except backups.BackupError as error:
        print(error, file=sys.stderr)
        return 1
    print("Done. Reload the website now.")
    if before:
        print(f"What was there before is in {before.path}")
    return 0


def reset_password(app: Flask, username: str, ask: Optional[Callable[[str], str]] = None) -> int:
    """Ask for a new password in the terminal. For when someone forgets theirs."""
    ask = ask or getpass.getpass
    conn = db.connect(app.config["DATABASE"])
    try:
        user = db.find_user(conn, username)
        if user is None or user.is_demo:
            names = db.usernames(conn)
            print(f"There's no account called {username}.", file=sys.stderr)
            print("Accounts: " + ", ".join(names) if names else "There are no accounts yet.", file=sys.stderr)
            return 1
        try:
            first = ask(f"New password for {user.username}: ")
            second = ask("Type it again: ")
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled. The password hasn't changed.", file=sys.stderr)
            return 1
        errors: Dict[str, str] = {}
        password = auth.check_new_password(first, second, errors, username=user.username)
        if password is None:
            print(next(iter(errors.values())), file=sys.stderr)
            return 1
        db.set_password(conn, user.id, auth.hash_password(password, app.config["PASSWORD_HASH_METHOD"]))
        db.clear_login_failures(conn, auth.username_key(user.username))
        print(f"Password changed for {user.username}. Every browser has been logged out, so log in with the new one.")
        return 0
    finally:
        conn.close()


def _ask_until_valid(ask: Callable[[str], str], prompt: str, check: Callable[[str], Optional[str]]) -> str:
    for _ in range(5):
        value = ask(prompt).strip()
        problem = check(value)
        if problem is None:
            return value
        print(problem, file=sys.stderr)
    raise KeyboardInterrupt


def setup_google(
    app: Flask,
    ask: Optional[Callable[[str], str]] = None,
    ask_secret: Optional[Callable[[str], str]] = None,
    port: int = DEFAULT_PORT,
) -> int:
    """Ask for the Google client's details in the terminal and save them in the instance folder."""
    ask = ask or input
    ask_secret = ask_secret or getpass.getpass
    print("Set up Google sign-in. You need an OAuth client from Google Cloud; the README shows how to make one.\n")
    try:
        client_id = _ask_until_valid(ask, "Client ID: ", google_auth.check_client_id)
        client_secret = _ask_until_valid(
            ask_secret, "Client secret (it won't show as you type): ", google_auth.check_client_secret
        )

        def check_url(value: str) -> Optional[str]:
            return google_auth.normalize_public_url(value)[1]

        print("\nThe website's address, like https://yourname.pythonanywhere.com")
        public_url = _ask_until_valid(ask, "Leave it empty if the tracker only runs on this computer: ", check_url)
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled. Nothing was saved.", file=sys.stderr)
        return 1

    settings = google_auth.Settings(client_id, client_secret, google_auth.normalize_public_url(public_url)[0])
    path = google_auth.save_settings(app.instance_path, settings)
    callback = settings.redirect_uri(f"http://127.0.0.1:{port}")
    print(f"\nSaved in {path}")
    print("In Google Cloud, this client's Authorized redirect URIs must include exactly:")
    print(f"  {callback}")
    if os.environ.get("GOOGLE_CLIENT_ID") or os.environ.get("GOOGLE_CLIENT_SECRET"):
        print("Note: the GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables are set, and they win.")
    if settings.public_url:
        print("Then reload the website. On PythonAnywhere, press Reload on the Web tab.")
    else:
        print("Then start the tracker with: python -m gym_tracker")
    return 0


def add_demo(app: Flask) -> int:
    conn = db.connect(app.config["DATABASE"])
    try:
        added, _shares = add_demo_people(conn, app.config.get("TODAY") or date.today())
        total = db.count_demo_people(conn)
        accounts = db.usernames(conn)
    finally:
        conn.close()
    if added:
        print(f"Added {added} demo lifters. Their lifts count in averages.")
    else:
        print(f"The {total} demo lifters were already there.")
    if accounts:
        print("They share their progress with: " + ", ".join(accounts) + ", and with any account made later.")
    else:
        print("They'll share their progress with every account you create.")
    print("Remove them with: python -m gym_tracker --remove-demo-people")
    return 0


def remove_demo(app: Flask) -> int:
    conn = db.connect(app.config["DATABASE"])
    try:
        removed = db.delete_demo_people(conn)
    finally:
        conn.close()
    print(f"Removed {removed} demo lifters." if removed else "There were no demo lifters to remove.")
    return 0


def show_reports(app: Flask) -> int:
    """List what's been reported, with any picture saved next to the database so it can be opened."""
    conn = db.connect(app.config["DATABASE"])
    try:
        found = posts.reports(conn)
    finally:
        conn.close()
    if not found:
        print("Nothing has been reported.")
        return 0
    reasons = dict(feed.REASONS)
    folder = Path(app.config["DATABASE"]).resolve().parent / "reported"
    for row in found:
        when = datetime.fromtimestamp(row["at"]).strftime("%d %b %Y, %H:%M")
        thing = "comment" if row["comment_id"] else "story or post"
        print(f"\nReport {row['id']}, {when}: a {thing} by {row['who']}")
        print(f"  Reason: {reasons.get(row['reason'], row['reason'])}. Reported by {row['by'] or 'a deleted account'}.")
        if row["words"]:
            print(f"  It says: {row['words']}")
        if row["jpeg"]:
            folder.mkdir(exist_ok=True)
            picture = folder / f"report-{row['id']}.jpg"
            picture.write_bytes(row["jpeg"])
            print(f"  Picture: {picture}")
    print("\nTo delete it:    python -m gym_tracker --take-down NUMBER")
    print("To leave it up:  python -m gym_tracker --dismiss-report NUMBER")
    return 0


def settle_report(app: Flask, number: int, *, remove: bool) -> int:
    conn = db.connect(app.config["DATABASE"])
    try:
        done = posts.settle_report(conn, number, remove=remove)
    finally:
        conn.close()
    if not done:
        print(f"There's no report {number}. See them with: python -m gym_tracker --reports", file=sys.stderr)
        return 1
    picture = Path(app.config["DATABASE"]).resolve().parent / "reported" / f"report-{number}.jpg"
    if picture.exists():
        picture.unlink()
    print("Deleted what was reported." if remove else "Left it up, and finished with the report.")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    config: Dict[str, object] = {"DATABASE": args.db} if args.db else {}
    if args.setup_google:
        config["GOOGLE"] = None  # don't read the old settings, which may be what's being fixed
    try:
        app = create_app(config or None)
    except google_auth.SettingsError as error:
        print(error, file=sys.stderr)
        return 1
    if args.setup_google:
        return setup_google(app, port=args.port)
    if args.reset_password is not None:
        return reset_password(app, args.reset_password)
    if args.add_demo_people:
        return add_demo(app)
    if args.remove_demo_people:
        return remove_demo(app)
    if args.owner is not None:
        return make_owner(app, args.owner)
    if args.backup:
        return back_up(app)
    if args.restore is not None:
        return restore(app, args.restore)
    if args.reports:
        return show_reports(app)
    if args.take_down is not None:
        return settle_report(app, args.take_down, remove=True)
    if args.dismiss_report is not None:
        return settle_report(app, args.dismiss_report, remove=False)

    app.config["BACKUPS"] = True
    settings = app.config["GOOGLE"]
    on_this_computer = args.host in LOOPBACK
    if settings is None and on_this_computer:
        app.config["LOCAL_SIGN_IN"] = True
    shown_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    if ":" in shown_host:
        shown_host = f"[{shown_host}]"
    address = f"http://{shown_host}:{args.port}"
    print(f"\n{APP_NAME} is running at {address}")
    print("Open that address in your browser. Press Ctrl+C here to stop.")
    if settings is not None:
        print(f"Google sign-in is on. Google sends people back to {settings.redirect_uri(address)}")
    elif on_this_computer:
        print("Google sign-in isn't set up, so on this computer you log in with just a username.")
        print("To set it up: python -m gym_tracker --setup-google")
    else:
        print("Google sign-in isn't set up, so nobody can log in. Set it up with: python -m gym_tracker --setup-google")
    print()
    try:
        app.run(host=args.host, port=args.port, debug=args.debug)
    except OSError as error:
        # For example, Windows can reserve some ports for other software.
        print(f"Couldn't start on port {args.port}: {error}", file=sys.stderr)
        print(f"Try another port, for example: python -m gym_tracker --port {args.port + 1}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
