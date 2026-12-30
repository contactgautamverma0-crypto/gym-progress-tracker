"""Finding an exercise by typing: names, nicknames, muscles, equipment and typos."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from gym_tracker import exercise_library as lib

SCRIPT = Path(__file__).resolve().parent.parent / "gym_tracker" / "static" / "js" / "exercise-search.js"


def names(query, **filters):
    return [guide.name for guide in lib.filtered(query=query, **filters)]


@pytest.mark.parametrize(
    "query, first",
    [
        ("bench", "Bench press"),
        ("leg press", "Leg press"),
        ("pullup", "Pull-up"),
        ("OHP", "Overhead press"),
        ("sqat", "Back squat"),  # a missing letter
        ("deadlfit", "Deadlift"),  # two swapped
        ("overhed pres", "Overhead press"),
        ("rdl", "Romanian deadlift"),
        ("pecs", "Bench press"),
    ],
)
def test_the_best_match_comes_first(query, first):
    assert names(query)[0] == first


def test_searching_by_muscle_and_equipment_together():
    assert {"Triceps pushdown", "Overhead triceps extension", "V-bar pushdown"} <= set(names("triceps cable"))
    for query, equipment in (("triceps cable", "cable"), ("db curl", "dumbbell"), ("home chest", "bodyweight")):
        assert {guide.equipment for guide in lib.filtered(query=query)} == {equipment}
    assert names("db curl")[0] == "Dumbbell curl"
    assert {"Push-up", "Dips"} <= set(names("home chest"))


def test_every_word_has_to_fit():
    assert names("cable squat") == []
    assert names("underwater basket") == []


def test_words_that_dont_narrow_it_down_are_skipped():
    assert set(names("exercises for calves")) == set(names("calves"))
    assert len(names("the")) < 5  # nothing else to go on, so only names with it in, like "Behind-the-back shrug"


def test_muscles_only_find_exercises_that_mainly_train_them():
    assert "Push-up" not in names("abs")
    assert "Face pull" not in names("lats")  # upper back and rear shoulders, not lats
    assert names("traps")[0] == "Barbell shrug" and "Deadlift" not in names("traps")
    assert names("biceps").index("Chin-up") > names("biceps").index("Concentration curl")  # curls come first


def test_search_works_with_the_other_filters():
    assert names("press", muscle="chest", equipment="machine") == [
        "Machine chest press",
        "Smith machine bench press",
        "Smith machine decline press",
        "Smith machine incline press",
        "Incline chest press machine",
        "Decline chest press machine",
    ]
    assert names("curl", equipment=("cable", "machine"), group="arms") == [
        "Cable curl",
        "Machine preacher curl",
        "Rope hammer curl",
        "One-arm cable curl",
        "Cable wrist curl",
    ]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the browser's version")
def test_the_browser_finds_the_same_exercises():
    queries = ["bench", "leg press", "triceps cable", "sqat", "deadlfit", "overhed pres", "pec", "hams", "rear delt"]
    queries += ["home chest", "exercises for chest", "the", "x", "cable squat", "Pull-up!", "incline db", "calf"]
    queries += ["traps", "bicep curl", "  ", "3", "tricpes", "shouldr press", "machien"]
    code = """
      const search = require(process.argv[1]);
      const { guides, queries, skip } = JSON.parse(require("fs").readFileSync(0, "utf8"));
      const items = guides.map((guide) => search.prepare(guide.names, guide.tags));
      const words = new Set(skip);
      console.log(JSON.stringify(queries.map((query) => items.map((item) => search.score(item, query, words)))));
    """
    data = {
        "guides": [{"names": "|".join(guide.names), "tags": "|".join(guide.tags)} for guide in lib.GUIDES],
        "queries": queries,
        "skip": sorted(lib.SKIP_WORDS),
    }
    run = subprocess.run(["node", "-e", code, str(SCRIPT)], input=json.dumps(data), capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    for query, scores in zip(queries, json.loads(run.stdout)):
        assert scores == [lib.match_score(guide, query) for guide in lib.GUIDES], query
