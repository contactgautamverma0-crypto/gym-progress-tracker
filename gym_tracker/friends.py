"""You against the people who share with you: loading both sides, and the score cards on Home, Profile and Friends."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Sequence, Tuple

from . import badges, db, versus
from .compare import Matchup, match_lifts
from .lifts import Lift, Totals, load_lifts, totals_for

ON_A_CARD = 3  # each one means loading someone's workouts


@dataclass(frozen=True)
class Side:
    """One person's training."""

    lifts: Sequence[Lift]
    cardio: Sequence[date]
    awards: badges.Collection
    totals: Totals


def load_side(
    conn: sqlite3.Connection, user_id: int, day: date, *, include_sample: bool, lifts: Optional[List[Lift]] = None
) -> Side:
    if lifts is None:
        lifts = load_lifts(conn, user_id, include_sample=include_sample)
    cardio = db.cardio_days(conn, user_id)
    return Side(lifts, cardio, badges.shared_collection(lifts, day, cardio), totals_for(lifts, day, cardio))


@dataclass(frozen=True)
class FaceOff:
    """You and one other person, with the score between you."""

    user: db.User
    mine: Side
    theirs: Side
    matchups: Sequence[Matchup]
    tallies: Sequence[versus.Tally]
    score: versus.Score

    @property
    def started(self) -> bool:
        return bool(self.theirs.lifts)

    @property
    def verdict(self) -> str:
        if not self.started:
            return "No workouts yet"
        if self.score.mine == self.score.theirs:
            return "Dead level"
        return "You're winning" if self.score.mine > self.score.theirs else f"{self.user.username} is winning"


def face_off(conn: sqlite3.Connection, mine: Side, other: db.User, day: date) -> FaceOff:
    theirs = load_side(conn, other.id, day, include_sample=False)
    matchups, _ = match_lifts(mine.lifts, theirs.lifts)
    tallies = versus.tallies(mine.totals, theirs.totals, mine.awards.count, theirs.awards.count)
    return FaceOff(other, mine, theirs, matchups, tallies, versus.score(tallies, matchups))


@dataclass(frozen=True)
class Board:
    """What the friends card shows."""

    rivals: Tuple[FaceOff, ...] = ()
    more: int = 0  # people beyond the ones on the card
    waiting: Tuple[db.User, ...] = ()  # they can see yours, but haven't shared theirs


def friends_board(
    conn: sqlite3.Connection, user_id: int, day: date, *, lifts: Optional[List[Lift]] = None, most: int = ON_A_CARD
) -> Board:
    """Your score against each friend, whoever trained last first. Demo lifters are left to the Friends page."""
    sharing = [share.user for share in db.people_sharing_with_me(conn, user_id) if not share.user.is_demo]
    known = {user.id for user in sharing}
    waiting = tuple(share.user for share in db.people_i_share_with(conn, user_id) if share.user.id not in known)
    if not sharing:
        return Board(waiting=waiting)
    latest = {user.id: max(db.active_days(conn, user.id, include_sample=False), default=date.min) for user in sharing}
    sharing.sort(key=lambda user: (-latest[user.id].toordinal(), user.username.lower()))
    mine = load_side(conn, user_id, day, include_sample=True, lifts=lifts)
    rivals = tuple(face_off(conn, mine, user, day) for user in sharing[:most])
    return Board(rivals, len(sharing) - len(rivals), waiting)
