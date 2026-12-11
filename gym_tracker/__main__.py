"""Start the app with ``python -m gym_tracker``."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from . import __version__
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
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    app = create_app({"DATABASE": args.db} if args.db else None)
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
