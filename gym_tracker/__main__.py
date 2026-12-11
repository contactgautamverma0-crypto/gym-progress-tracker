"""Start the app with ``python -m gym_tracker``, or run one of its account tools."""

from __future__ import annotations

import argparse
import getpass
import sys
from datetime import date
from typing import Callable, Dict, List, Optional

from flask import Flask

from . import __version__, auth, db
from .demo_people import DEMO_PEOPLE, add_demo_people
from .web import create_app

DEFAULT_PORT = 8000  # not 5000, which macOS uses for AirPlay


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m gym_tracker",
        description="Run the Gym Progress Tracker in your browser.",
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
    tools = parser.add_argument_group("account tools (each one runs and exits instead of starting the app)")
    actions = tools.add_mutually_exclusive_group()
    actions.add_argument("--reset-password", metavar="USERNAME", help="set a new password for an account")
    actions.add_argument(
        "--add-demo-people",
        action="store_true",
        help=f"add {len(DEMO_PEOPLE)} demo lifters who share their progress with every account",
    )
    actions.add_argument("--remove-demo-people", action="store_true", help="remove the demo lifters and their workouts")
    return parser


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


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    app = create_app({"DATABASE": args.db} if args.db else None)
    if args.reset_password is not None:
        return reset_password(app, args.reset_password)
    if args.add_demo_people:
        return add_demo(app)
    if args.remove_demo_people:
        return remove_demo(app)

    shown_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print(f"\nGym Progress Tracker is running at http://{shown_host}:{args.port}")
    print("Open that address in your browser. Press Ctrl+C here to stop.\n")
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
