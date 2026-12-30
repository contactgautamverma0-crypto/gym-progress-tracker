import json
import re
from pathlib import Path

import pytest

from gym_tracker import exercise_library as lib
from gym_tracker.forms import MAX_NAME_LENGTH

STATIC = Path(__file__).resolve().parent.parent / "gym_tracker" / "static"


def text(response):
    return response.get_data(as_text=True)


def matches(page):
    """The exercises listed as matching the filters, in order."""
    found = re.search(r'<ul class="ex-list" data-finder-matches( hidden)?>(.*?)</ul>', page, re.S)
    assert found
    return [] if found.group(1) else re.findall(r'data-guide="([^"]+)"', found.group(2))


# --- the catalogue ---


def test_there_are_plenty_of_exercises_with_unique_slugs():
    slugs = [guide.slug for guide in lib.GUIDES]
    assert len(slugs) >= 440
    assert len(slugs) == len(set(slugs))


@pytest.mark.parametrize("guide", lib.GUIDES, ids=lambda guide: guide.slug)
def test_every_guide_is_complete(guide):
    assert guide.group in lib.GROUP_NAMES
    assert guide.equipment in lib.EQUIPMENT_NAMES
    assert guide.primary
    assert len(guide.steps) == 3
    assert 20 < len(guide.summary) <= 140, "keep descriptions short"
    assert guide.tip
    for picture in guide.pictures:
        assert (STATIC / guide.picture(picture)).is_file()
    assert (STATIC / guide.thumbnail).is_file()
    assert len(guide.name) <= MAX_NAME_LENGTH
    for muscle in guide.muscles:
        assert muscle in lib.MUSCLE_NAMES
    assert len(set(guide.muscles)) == len(guide.muscles)


def test_names_and_aliases_never_point_at_two_guides():
    seen = {}
    for guide in lib.GUIDES:
        for name in (guide.name,) + guide.aliases:
            key = lib.name_key(name)
            assert seen.setdefault(key, guide.slug) == guide.slug, name


def test_every_muscle_is_used_and_has_a_place_on_the_body_map():
    used = {muscle for guide in lib.GUIDES for muscle in guide.muscles}
    assert used == set(lib.MUSCLE_NAMES) == set(lib.MUSCLE_AREAS)
    drawing = (STATIC / "body.svg").read_text()
    for side, areas in lib.BODY_SIDES.items():
        assert f'<g id="{side}">' in drawing
        for area in areas:
            assert f'id="{side}-{area}"' in drawing
    assert lib.BODY_SIDES["front"] | lib.BODY_SIDES["back"] == set(lib.AREA_NAMES)


def test_every_area_can_be_picked_and_finds_something():
    assert {key for key, _, _ in lib.PICKER_AREAS} == set(lib.AREA_NAMES)
    for key, side, box in lib.PICKER_AREAS:
        assert key in lib.BODY_SIDES[side] and len(box.split()) == 4
        assert lib.filtered(muscle=key), key


def test_pictures_carry_their_credit():
    credits = (STATIC / "exercises" / "CREDITS.md").read_text()
    assert "RepDB" in credits and "https://repdb.co" in credits


@pytest.mark.parametrize(
    "name, slug",
    [
        ("Bench press", "bench-press"),
        ("FLAT BENCH", "bench-press"),
        ("lat pull-down", "lat-pulldown"),
        ("Push-ups", "push-up"),
        ("Squat", "back-squat"),
        ("OHP", "overhead-press"),
        ("Tricep rope pushdown", "triceps-pushdown"),
        ("rdl", "romanian-deadlift"),
    ],
)
def test_finding_a_guide_by_name(name, slug):
    assert lib.find(name).slug == slug


def test_unknown_names_have_no_guide():
    assert lib.find("Zercher carry") is None
    assert lib.find("") is None


def test_filters():
    assert {guide.group for guide in lib.filtered(group="legs")} == {"legs"}
    triceps = lib.filtered(muscle="triceps")
    assert all("triceps" in guide.muscles for guide in triceps)
    assert "skull-crusher" in {guide.slug for guide in triceps}
    assert {guide.equipment for guide in lib.filtered(equipment="cable")} == {"cable"}
    assert lib.filtered(query="lat pull")[0].slug == "lat-pulldown"
    assert {guide.equipment for guide in lib.filtered(equipment=("cable", "machine"))} == {"cable", "machine"}
    assert {guide.slug for guide in lib.filtered(query="curl")} >= {"barbell-curl", "hammer-curl", "cable-curl"}
    assert {guide.slug for guide in lib.filtered(group="legs", equipment="cable")} == {
        "cable-pull-through",
        "cable-glute-kickback",
        "cable-hip-abduction",
    }


def test_bands_and_other_gear_have_their_own_filters():
    bands = {guide.slug for guide in lib.filtered(equipment="band")}
    assert bands >= {"band-pull-apart", "banded-side-walk", "band-row", "band-curl", "band-squat"}
    gear = {guide.slug for guide in lib.filtered(equipment="gear")}
    assert gear >= {"trx-row", "ring-dip", "ab-wheel-rollout", "medicine-ball-slam", "sled-push", "wrist-roller"}
    bodyweight = lib.filtered(equipment="bodyweight")
    assert not [guide.slug for guide in bodyweight if re.search(r"\b(TRX|Ring|Ball|Band|Banded)\b", guide.name)]
    # What's in the name is what it's filed under
    for word, key in (
        ("Dumbbell", "dumbbell"),
        ("Kettlebell", "kettlebell"),
        ("Cable", "cable"),
        ("Barbell", "barbell"),
    ):
        assert {guide.equipment for guide in lib.GUIDES if word in guide.name.split()} == {key}, word


def test_the_app_and_the_site_have_the_same_filters():
    app = (STATIC.parent.parent / "ios" / "App" / "ExercisesView.swift").read_text(encoding="utf-8")
    listed = app.split("static let equipment = [")[1].split("]")[0]
    assert re.findall(r'\("(\w+)", "([^"]+)"\)', listed) == list(lib.EQUIPMENT)


def test_muscle_filter_goes_by_main_muscles():
    abs_slugs = {guide.slug for guide in lib.filtered(muscle="abs")}
    assert abs_slugs >= {"plank", "hanging-leg-raise", "cable-crunch", "machine-crunch", "crunch", "sit-up"}
    assert all({"abs", "deep_core", "hip_flexors"} & set(lib.BY_SLUG[slug].primary) for slug in abs_slugs)
    assert "push-up" not in abs_slugs and "goblet-squat" not in abs_slugs
    assert all("triceps" in guide.primary for guide in lib.filtered(muscle="triceps"))
    assert [guide.slug for guide in lib.filtered(muscle="soleus")] == ["seated-calf-raise"]
    traps = {guide.slug for guide in lib.filtered(muscle="traps")}
    assert "barbell-shrug" in traps and "deadlift" not in traps


@pytest.mark.parametrize(
    "muscle, first, later",
    [
        ("biceps", "barbell-curl", "chin-up"),
        ("triceps", "triceps-pushdown", "dips"),
        ("glutes", "hip-thrust", "back-squat"),
        ("quads", "back-squat", "deadlift"),
        ("lower_back", "back-extension", "deadlift"),
        ("rear_delts", "reverse-pec-deck", "face-pull"),
    ],
)
def test_exercises_for_a_muscle_come_before_ones_that_also_train_it(muscle, first, later):
    slugs = [guide.slug for guide in lib.filtered(muscle=muscle)]
    assert slugs[0] == first
    assert later not in slugs or slugs.index(later) > 2


def test_only_a_20_kg_barbell_logs_as_one():
    for name in ("EZ bar curl", "Trap bar deadlift", "T-bar row", "Landmine press", "Preacher curl", "Skull crusher"):
        assert lib.find(name).log_equipment == "other", name
    assert lib.find("Sumo deadlift").log_equipment == "barbell"


def test_machine_exercises():
    machines = [guide for guide in lib.GUIDES if guide.equipment == "machine"]
    assert len(machines) >= 20
    assert {guide.group for guide in machines} == {key for key, _ in lib.GROUPS} - {"full"}
    for name in (
        "Chest press",
        "Pec deck",
        "Hack squat",
        "Seated leg curl",
        "Smith squat",
        "Ab machine",
        "Dip machine",
    ):
        assert lib.find(name) is not None and lib.find(name).equipment == "machine", name
    assert lib.find("Pec deck").log_equipment == "other"


def test_abs_page_has_no_push_ups(browser):
    page = text(browser.get("/library?muscle=abs"))
    assert matches(page)[:4] == ["plank", "crunch", "hanging-leg-raise", "cable-crunch"]
    assert "push-up" not in matches(page) and f"{len(matches(page))} exercises for abs" in page


def test_related_exercises_share_a_main_muscle_first():
    bench = lib.BY_SLUG["bench-press"]
    related = lib.related(bench)
    assert bench not in related
    assert all("chest" in guide.primary for guide in related)


# --- the pages ---


def test_the_library_needs_an_account(guest):
    assert guest.get("/library").status_code in (302, 303)
    assert guest.get("/library/bench-press").status_code in (302, 303)


def test_the_library_starts_with_the_most_common_exercises(browser):
    page = text(browser.get("/library"))
    assert matches(page) == []  # nothing's filtered, so they're under their body part
    for key, _ in lib.GROUPS:
        section = page.split(f'id="ex-{key}"')[1].split("</section>")[0]
        slugs = [guide.slug for guide in lib.GUIDES if guide.group == key]
        assert re.findall(r'data-guide="([^"]+)"', section) == slugs[:4]
        assert f'href="/library?group={key}" data-finder-more="{key}">Show all {len(slugs)}<' in section
        assert matches(text(browser.get(f"/library?group={key}"))) == slugs  # where "Show all" goes without a script
    assert 'href="https://repdb.co"' in page
    assert 'href="/library"' in text(browser.get("/"))  # in the menu


def test_filtering_by_muscle_hides_the_rest(browser):
    page = text(browser.get("/library?muscle=triceps"))
    assert "skull-crusher" in matches(page) and "back-squat" not in matches(page)
    assert f"{len(matches(page))} exercises for triceps" in page
    picked = re.findall(r'<a class="muscle-pick is-active" href="([^"]+)" data-pick="muscle" data-value="(\w+)"', page)
    assert picked == [("/library", "triceps")]  # tapping it again turns it off
    assert 'aria-current="true"' in page
    # One muscle from an exercise's own page, finer than the body map
    page = text(browser.get("/library?muscle=rear_delts"))
    assert {"face-pull", "reverse-pec-deck", "dumbbell-reverse-fly"} <= set(matches(page))
    assert "exercises for rear shoulders" in page and "overhead-press" not in matches(page)


def test_filters_combine_and_ignore_nonsense(browser):
    page = text(browser.get("/library?group=legs&q=squat"))
    assert "goblet-squat" in matches(page)
    assert "leg-press" not in matches(page) and "bench-press" not in matches(page)
    page = text(browser.get("/library?muscle=chest&equipment=cable&equipment=machine"))
    assert matches(page)[:3] == ["machine-chest-press", "cable-fly", "pec-deck"]
    assert {lib.BY_SLUG[slug].equipment for slug in matches(page)} == {"cable", "machine"}
    assert page.count('class="kit-pick is-active"') == 2
    assert 'href="/library?muscle=chest&amp;equipment=machine" data-pick="equipment" data-value="cable"' in page
    page = text(browser.get("/library?muscle=ears&group=feet&equipment=spoon"))
    assert matches(page) == [] and re.search(r'class="finder__status" hidden', page)


def test_nothing_matching_says_so(browser):
    page = text(browser.get("/library?q=underwater+basket"))
    assert re.search(r'<div class="finder__empty" data-finder-empty>', page)
    assert 'href="/log?exercise=underwater+basket"' in page  # so log it as your own


def test_the_finder_gets_everything_it_searches_by(browser):
    browser.log(exercise="Zercher carry", weight="60", reps="10")
    browser.log(exercise="Flat bench", weight="80", reps="5")
    page = text(browser.get("/library"))
    data = json.loads(re.search(r'id="finder-data">(.*?)</script>', page, re.S).group(1))
    response = browser.get(data["library"])
    assert "immutable" in response.headers["Cache-Control"]  # the address changes when the exercises do
    assert "immutable" not in browser.get("/library/exercises.json?v=old").headers.get("Cache-Control", "")
    exercises = response.get_json()
    assert [each["id"] for each in exercises if each["group"] != "cardio"] == [guide.slug for guide in lib.GUIDES]
    bench = exercises[0]
    assert bench["names"].startswith("Bench press|Barbell bench press|")
    assert bench["fits"] == {"chest": 0} and "pecs" in bench["tags"].split("|")[0].split()
    assert 'href="/library/bench-press"' in bench["row"] and "You log this" not in bench["row"]
    assert "You log this" in data["yours"]["marked"]["bench-press"]  # only your page says so
    (own,) = data["yours"]["own"]  # your own exercises are found too
    assert own["names"] == "Zercher carry" and 'href="/exercises/1"' in own["row"]


def test_the_exercise_list_needs_an_account(guest):
    assert guest.get("/library/exercises.json").status_code in (302, 303)


def test_your_lifts_come_first(browser):
    assert "Your lifts" not in text(browser.get("/library"))
    browser.log(exercise="Zercher carry", weight="60", reps="10")
    page = text(browser.get("/library"))
    yours = page.split('id="ex-yours"')[1].split("</section>")[0]
    assert 'href="/exercises/1"' in yours and "80.0</strong> kg max" in yours
    assert 'href="/log?exercise=Zercher+carry"' in yours
    own = page.split('id="ex-own"')[1].split("</section>")[0]
    assert "Your own exercise" in own


def test_the_library_marks_exercises_you_log(browser):
    assert "You log this" not in text(browser.get("/library"))
    browser.log(exercise="Squat", weight="100", reps="5")
    page = text(browser.get("/library"))
    assert "You log this" in page.split('href="/library/back-squat"')[1].split("</li>")[0]


def test_a_guide_page(browser):
    page = text(browser.get("/library/bench-press"))
    guide = lib.BY_SLUG["bench-press"]
    assert guide.summary in page
    for step in guide.steps:
        assert step in page
    assert guide.tip in page
    assert "/static/exercises/bench-press-start.webp" in page
    assert "/static/exercises/bench-press-peak.webp" in page
    assert re.search(r'body-figure__area--4" href="/static/body.svg\?v=[^"]+#front-chest"', page)
    assert re.search(r'body-figure__area--1" href="/static/body.svg\?v=[^"]+#back-triceps"', page)
    assert 'href="/library?muscle=chest"' in page and 'href="/library?muscle=front_delts"' in page
    assert "/log?exercise=Bench+press&amp;equipment=barbell" in page
    assert "Similar exercises" in page
    assert 'href="https://repdb.co"' in page


def test_pictures_from_the_other_set_get_their_own_credit(browser):
    guide = lib.find("Single arm high cable row")
    assert guide.slug == "one-arm-chest-supported-cable-row" and guide.open_pictures
    page = text(browser.get(f"/library/{guide.slug}"))
    assert "Open Exercise Illustrations" in page and "repdb.co" not in page


def test_a_plank_has_one_picture(browser):
    page = text(browser.get("/library/plank"))
    assert "/static/exercises/plank-main.webp" in page
    assert "data-viewer-controls" not in page


def test_unknown_guides_are_not_found(browser):
    assert browser.get("/library/moon-walk").status_code == 404


def test_a_guide_knows_your_lift_by_any_of_its_names(browser):
    browser.log(exercise="Flat bench", weight="80", reps="5")
    page = text(browser.get("/library/bench-press"))
    assert "Your best:" in page
    assert "/log?exercise=Flat+bench&amp;equipment=barbell" in page
    assert 'href="/exercises/1"' in page


def test_your_exercise_page_links_to_its_guide(browser):
    browser.log(exercise="Lat pulldown", weight="50", reps="10", equipment="other")
    page = text(browser.get("/exercises/1"))
    assert "How to do it" in page
    assert 'href="/library/lat-pulldown"' in page

    browser.log(exercise="Zercher carry", weight="60", reps="10")
    assert "How to do it" not in text(browser.get("/exercises/2"))


def test_the_log_form_suggests_library_exercises(browser):
    browser.log(exercise="Flat bench", weight="80", reps="5")
    page = text(browser.get("/log"))
    assert '<option value="Cable fly">' in page
    assert '<option value="Bench press">' not in page  # you log it as Flat bench
    equipment = json.loads(re.search(r'id="library-equipment">(.*?)</script>', page).group(1))
    assert "cable fly" in equipment["other"].split("|") and "ez bar curl" in equipment["other"].split("|")
    assert "hammer curl" in equipment["dumbbell"].split("|")


def test_logging_from_a_guide_picks_its_equipment(browser):
    page = text(browser.get("/log?exercise=Cable+fly"))
    assert re.search(r'value="other"[^>]*checked', page)


def test_pictures_are_served(app):
    response = app.test_client().get("/static/exercises/cable-fly-start.webp")
    assert response.status_code == 200
    assert response.mimetype == "image/webp"
