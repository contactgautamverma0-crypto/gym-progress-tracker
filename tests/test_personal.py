"""Goals together, what they eat, what hurts, and the week, warm-ups and diet plan made from it."""

import itertools
import re

import pytest

from gym_tracker import cardio, coach, db, diet, foods, injuries, warmups
from gym_tracker import exercise_library as library
from gym_tracker.personal import AVOIDS, CUISINES, DIETS, LIKES, REGIONS, Personal, food_answers
from gym_tracker.targets import GOALS, WEIGHT_GOALS, combined, suggest

ME = {"bodyweight": 80.0, "height": 69, "age": 23, "sex": "male", "activity": "moderate"}
FORM = {**ME, "bodyweight": "80", "height_feet": "5", "height_inches": "9", "age": "23"}


def text(response):
    return response.get_data(as_text=True)


def stored(app, what, *args, user=1):
    conn = db.connect(app.config["DATABASE"])
    try:
        return what(conn, user, *args)
    finally:
        conn.close()


# --- goals ---


def test_losing_weight_and_building_muscle_together():
    both, only = suggest(**ME, goals=("lose", "muscle")), suggest(**ME, goals=("lose",))
    assert both.goal.name == "Lose weight and build muscle"
    assert only.kcal < both.kcal < both.used and both.protein == 160


def test_every_mix_of_goals_makes_sense():
    for count in (1, 2, 3):
        for goals in itertools.combinations(GOALS, count):
            clash = sum(goal in WEIGHT_GOALS for goal in goals) > 1
            assert (combined(goals) is None) == clash, goals
            if not clash:
                plan = suggest(**ME, goals=goals)
                assert plan.change < 0 if "lose" in goals else plan.change >= 0
                assert plan.protein <= 160


def test_goals_are_saved_together_and_the_iphone_app_keeps_them(app, browser):
    browser.post("/about-you", {**FORM, "goal": ["lose", "muscle"]})
    user = stored(app, db.get_user)
    assert user.goals == ("lose", "muscle") and user.goal == "lose"
    page = text(browser.get("/about-you"))
    assert len(re.findall(r'type="checkbox" name="goal" value="(?:lose|muscle)" checked', page)) == 2
    assert "Lose weight and build muscle" in text(browser.get("/your-target"))


def test_opposite_goals_are_explained(app, browser):
    page = browser.post("/about-you", {**FORM, "goal": ["lose", "gain"]})
    assert "Pick just one of lose weight" in text(page) and stored(app, db.get_user).goals == ()


# --- the questions ---


def test_food_answers_are_checked():
    answers = food_answers(Personal(), "veg", "mars", likes=["paneer", "chicken", "sand"], avoids=["nuts", "x"])
    assert answers == Personal(diet="veg", likes=("paneer",), avoids=("nuts",))


def test_injuries_need_a_place(app, browser):
    assert browser.post("/about-you/injuries", {"hurts": "yes"}).status_code == 422
    browser.post("/about-you/injuries", {"hurts": "yes", "spots": ["knee", "other", "tail"]})
    assert stored(app, db.personal).injuries == ("knee", "other") and stored(app, db.personal).sore == ("knee",)
    page = text(browser.get("/about-you/injuries"))
    assert "stop doing it" in page and "doctor or physio" in page
    browser.post("/about-you/injuries", {"hurts": "no", "spots": ["knee"]})
    assert stored(app, db.personal).injuries == ()


def test_nobody_else_sees_what_you_eat_or_what_hurts(app, browser, make_browser):
    browser.log()
    browser.post("/about-you/food", {"diet": "vegan"})
    browser.post("/about-you/injuries", {"hurts": "yes", "spots": ["knee"]})
    friend = make_browser("friend")
    browser.post("/sharing", {"username": "friend"})
    page = text(friend.get("/people/lifter")).lower()
    page = re.sub(r'name="csrf_token" value="[^"]*"', "", page)  # random letters, which can spell anything
    assert "vegan" not in page and "injur" not in page and "sore" not in page


# --- injuries ---


def test_the_rules_name_real_exercises():
    kinds = {kind.key for kind in cardio.KINDS}
    for spot in injuries.SPOTS:
        assert spot.fine <= set(library.BY_SLUG), spot.key
        assert spot.cardio <= kinds
        assert not spot.cardio >= kinds


@pytest.mark.parametrize(
    "spot,out,fine",
    [
        ("knee", "back-squat leg-extension walking-lunge jump-squat burpee step-up", "hip-thrust bench-press pull-up"),
        ("shoulder", "overhead-press bench-press dips pull-up snatch upright-row", "leg-press machine-row leg-curl"),
        (
            "lower_back",
            "deadlift back-squat good-morning kettlebell-swing sit-up barbell-row",
            "leg-extension bird-dog",
        ),
        ("elbow", "skull-crusher barbell-curl chin-up dips close-grip-bench-press", "leg-press lateral-raise"),
        ("wrist", "push-up front-squat handstand-push-up barbell-wrist-curl", "leg-press lat-pulldown"),
        ("neck", "barbell-shrug overhead-press back-squat handstand-push-up", "leg-press machine-row"),
        ("hip", "back-squat hip-adduction lunge deadlift hanging-leg-raise", "leg-extension bench-press"),
        ("ankle", "standing-calf-raise box-jump lunge farmers-walk", "leg-extension bench-press"),
        ("upper_back", "barbell-row deadlift barbell-shrug pull-up face-pull", "leg-press bench-press"),
    ],
)
def test_what_each_sore_spot_leaves_out(spot, out, fine):
    for slug in out.split():
        assert injuries.strains(library.BY_SLUG[slug], [spot]) == [spot], slug
    for slug in fine.split():
        assert slug not in library.BY_SLUG or not injuries.strains(library.BY_SLUG[slug], [spot]), slug


# --- the week ---


@pytest.mark.parametrize("place", coach.PLACES)
@pytest.mark.parametrize("days", coach.WEEKDAYS)
def test_every_week_has_enough_and_nothing_that_hurts(days, place):
    for count in (0, 1, 2):
        for sore in itertools.combinations(injuries.BY_KEY, count):
            week = coach.make_week(coach.Wish(days, place, ("lose", "muscle"), sore))
            lifting = [day for day in week if day.exercises]
            assert [day.weekday for day in week] == list(range(7)) and len(lifting) == days
            for day in lifting:
                guides = [library.find(name) for name in day.exercises]
                assert len(set(day.exercises)) == len(day.exercises) >= 2, (sore, day)
                assert not any(injuries.strains(guide, sore) for guide in guides)
                assert not any(injuries.cardio_strains(kind, sore) for kind in day.cardio)
                if place == "none":
                    assert {guide.equipment for guide in guides} == {"bodyweight"}


def test_goals_change_the_week():
    def cardio_days(*goals):
        return sum(bool(day.cardio) for day in coach.make_week(coach.Wish(4, "gym", goals)))

    assert cardio_days("lose") > cardio_days("maintain") > cardio_days("gain") == 0
    strong = coach.make_week(coach.Wish(4, "gym", ("strength",), (), 24))
    assert strong[0].exercises[0] == "Bench press" and strong[1].exercises[1] == "Deadlift"


def test_make_my_week(app, browser):
    browser.post("/about-you", {**FORM, "goal": ["lose", "muscle"]})
    browser.post("/about-you/injuries", {"hurts": "yes", "spots": ["knee"]})
    page = text(browser.get("/plan/make"))
    assert "lose weight and build muscle" in page and "Going round your <strong>knee</strong>" in page
    browser.post("/plan/make", {"days": "4", "place": "gym"})
    week = stored(app, db.plan_week)
    assert len(week) == 7 and sum(bool(day.exercises) for day in week.values()) == 4
    assert "Back squat" not in str(week) and "For your goals" in text(browser.get("/plan"))
    assert browser.post("/plan/make", {"days": "9", "place": "gym"}).status_code == 400
    assert browser.post("/plan/make", {"days": "3", "place": "moon"}).status_code == 400


def test_an_exercise_that_hurts_is_marked_and_can_be_swapped(app, browser):
    browser.post("/plan/4", {"parts": "legs", "exercise": ["Leg extension", "Seated leg curl"]})
    assert "Can load your" not in text(browser.get("/today?day=4"))
    browser.post("/about-you/injuries", {"hurts": "yes", "spots": ["ankle"]})
    assert "Can load your" not in text(browser.get("/today?day=4"))
    browser.post("/plan/4", {"parts": "legs", "exercise": ["Back squat", "Seated leg curl"]})
    page = text(browser.get("/today?day=4"))
    assert "Can load your ankle or foot" in page and "stop doing it" in page and "Swap for" in page
    assert "can load your ankle or foot" in text(browser.get("/plan"))
    browser.post("/plan/4/swap", {"exercise": "Back squat"})
    names = stored(app, db.plan_week)[4].exercises
    assert "Back squat" not in names and len(names) == 2 and names[1] == "Seated leg curl"
    assert not injuries.strains(library.find(names[0]), ["ankle"])
    assert browser.post("/plan/4/swap", {"exercise": "Nothing"}).status_code == 400


def test_suggestions_for_a_day_leave_out_what_hurts(browser):
    assert "Back squat" in text(browser.get("/plan/0")).split('id="picker-data"')[0]
    browser.post("/about-you/injuries", {"hurts": "yes", "spots": ["knee"]})
    page = text(browser.get("/plan/0")).split('id="picker-data"')[0]
    assert "Back squat" not in page and "can load your knee" in page


# --- warming up ---


@pytest.mark.parametrize("part", warmups.FOR_PART)
def test_a_warm_up_for_every_part(part):
    assert len(warmups.warmup([part]).moves) >= 3
    for spot in injuries.BY_KEY:
        found = warmups.warmup([part], [spot])
        assert found.moves and not any(move.strains([spot]) for move in found.moves)


def test_lighter_sets_come_up_to_the_weight():
    assert [(each.weight, each.reps) for each in warmups.lighter_sets(100, "barbell")] == [(50, 8), (75, 4), (90, 1)]
    assert [each.weight for each in warmups.lighter_sets(30, "barbell")] == [20, 22.5]
    assert warmups.lighter_sets(8, "dumbbell") == warmups.lighter_sets(None, "barbell") == []


def test_every_workout_starts_with_a_warm_up(browser):
    browser.log(exercise="Back squat", weight="100", reps="5", session_date="2026-12-04")
    browser.post("/plan/4", {"parts": "legs", "exercise": ["Back squat"]})
    page = text(browser.get("/today?day=4"))
    assert "Warm up first" in page and "Bodyweight squats" in page and "Back squat: 50 kg" in page
    browser.log(exercise="Back squat", weight="50", reps="5", session_date="2026-12-11")
    assert "Warm up first" not in text(browser.get("/today?day=4"))  # nor once you've started
    alone = text(browser.get("/warm-up?part=chest"))
    assert "Wall push-ups" in alone and "stop doing it" in alone
    browser.post("/about-you/injuries", {"hurts": "yes", "spots": ["wrist"]})
    assert "Wall push-ups" not in text(browser.get("/warm-up?part=chest"))


# --- the diet plan ---


def test_every_dish_in_a_meal_says_what_is_in_it():
    known = {"sources": set(LIKES)} | {"avoid": {tag for _, tags in AVOIDS.values() for tag in tags}}
    every = known["sources"] | known["avoid"] | {tag for _, _, tags in DIETS.values() for tag in tags}
    for dish, tags in diet.dish_tags().items():
        assert dish in foods.dishes() and tags <= every, dish
    for meal in diet.everything().values():
        assert set(meal.cuisines) <= set(CUISINES) and meal.kind in ("breakfast", "main", "snack")
        assert meal.kcal > 60 and meal.protein > 0, meal.slug


# Words in a food's own name that give away what's in it.
MEATY = r"chicken|beef|lamb|pork|turkey|steak|kebab|kofta|keema|bacon|ham\b|mince"
FISHY = r"fish|salmon|tuna|prawn|shrimp|sardine|poke|sushi"


def test_the_tags_agree_with_the_names():
    for dish, tags in diet.dish_tags().items():
        name = foods.dishes()[dish].name.lower()
        if re.search(MEATY, name):
            assert tags & {"chicken", "beef", "pork", "lamb"}, dish
        if re.search(FISHY, name):
            assert tags & {"fish", "shellfish"}, dish
        if re.search(r"paneer|yoghurt|milk|cheese|lassi|raita|butter chicken|feta", name):
            assert "dairy" in tags, dish
        if re.search(r"egg(?!plant)|omelette|shakshuka", name):
            assert "egg" in tags, dish
        if re.search(r"nut\b|nuts|almond|peanut|cashew|satay", name):
            assert "nuts" in tags, dish
        if re.search(r"bread|toast|roti|naan|pasta|paratha|sourdough|pita", name):
            assert "gluten" in tags, dish


@pytest.mark.parametrize("eats", DIETS)
def test_nothing_they_dont_eat_ever_gets_in(eats):
    for avoids in [(), *((key,) for key in AVOIDS), ("dairy", "gluten"), ("nuts", "soy")]:
        answers = Personal(diet=eats, avoids=avoids, likes=("rice",))
        for day in diet.make_week(answers, diet.Aim(2200, 130)):
            assert {plate.slot for plate in diet.plates(day)} >= {"breakfast", "lunch", "dinner", "snack"}
            for plate in diet.plates(day):
                assert not plate.meal.tags & answers.never, (plate.meal.slug, avoids)


@pytest.mark.parametrize("kcal,protein", [(1200, 80), (1600, 120), (2200, 150), (3000, 160), (3800, 190)])
@pytest.mark.parametrize("eats", ["all", "veg", "egg"])
def test_a_day_comes_close_to_the_target(eats, kcal, protein):
    for region in REGIONS:
        for day in diet.make_week(Personal(diet=eats, region=region), diet.Aim(kcal, protein)):
            plates = diet.plates(day)
            assert abs(sum(plate.total("kcal") for plate in plates) - kcal) < kcal * 0.08
            assert sum(plate.total("protein") for plate in plates) > protein * 0.85


def test_likes_and_places_change_the_meals():
    def names(**answers):
        week = diet.make_week(Personal(diet="all", **answers), diet.Aim(2200, 130))
        return [diet.everything()[each["meal"]] for day in week for each in day]

    indian = sum("indian" in meal.cuisines for meal in names(cuisines=("indian",)))
    asian = sum("indian" in meal.cuisines for meal in names(cuisines=("asian",)))
    assert indian > 10 > asian
    assert not any("beef" in meal.tags or "pork" in meal.tags for meal in names(region="south_asia"))
    assert len({meal.slug for meal in names() if meal.kind == "main"}) >= 10  # not the same few all week


def test_the_diet_plan_page(app, browser):
    assert browser.get("/food/plan").headers["Location"] == "/about-you/food"
    assert "ordinary" not in text(browser.get("/about-you/food"))
    assert browser.post("/about-you/food", {"diet": ""}).status_code == 422
    browser.post("/about-you", {**FORM, "goal": ["lose", "muscle"]})
    assert browser.post("/about-you/food", {"diet": "veg", "avoids": "nuts"}).headers["Location"] == "/food/plan"
    page = text(browser.get("/food/plan?weekday=2"))
    assert "Veg, without nuts and seeds" in page and "check every label" in page and "of 2,490" in page
    before = stored(app, db.diet_plan)
    browser.post("/food/plan/swap", {"weekday": "2", "at": "1"})
    after = stored(app, db.diet_plan)
    assert before["days"][2][1]["meal"] != after["days"][2][1]["meal"]
    assert before["days"][2][0] == after["days"][2][0] and before["days"][3] == after["days"][3]
    browser.post("/food/plan/log", {"weekday": "2", "at": "1"})
    items = diet.everything()[after["days"][2][1]["meal"]].items
    assert text(browser.get("/food")).count('class="food-entry__name') == len(items)
    browser.post("/food/plan/again", {"weekday": "2"})
    assert stored(app, db.diet_plan)["days"] != after["days"]
    assert browser.post("/food/plan/swap", {"weekday": "2", "at": "9"}).status_code == 400


def test_swapping_goes_through_the_choices_and_round_again(app, browser):
    browser.post("/about-you/food", {"diet": "vegan", "avoids": ["gluten", "soy", "nuts"]})
    browser.get("/food/plan?weekday=0")
    seen = []
    for _ in range(12):
        browser.post("/food/plan/swap", {"weekday": "0", "at": "0"})
        seen.append(stored(app, db.diet_plan)["days"][0][0]["meal"])
    fits = {meal.slug for meal in diet.allowed(stored(app, db.personal)) if meal.kind == "breakfast"}
    assert set(seen) == fits and all(one != two for one, two in zip(seen, seen[1:]))


def test_no_plan_is_ever_very_low_in_calories(app, browser):
    browser.post("/about-you", {**FORM, "goal": "lose"})
    browser.post("/food/targets", {"kcal": "700", "protein": "50", "carbs": "", "fat": ""})
    browser.post("/about-you/food", {"diet": "all"})
    page = text(browser.get("/food/plan?weekday=1"))
    assert "of 1,500" in page and "ask a doctor or dietitian first" in page
    day = diet.plates(stored(app, db.diet_plan)["days"][1])
    assert sum(plate.total("kcal") for plate in day) > 1380


def test_under_18s_get_ordinary_meals_and_no_numbers_to_hit(browser):
    browser.post("/about-you", {**FORM, "age": "16", "goal": "lose"})
    browser.post("/food/targets", {"kcal": "1200", "protein": "", "carbs": "", "fat": ""})
    browser.post("/about-you/food", {"diet": "all"})
    page = text(browser.get("/food/plan"))
    assert "eat when you&#39;re hungry" in page or "eat when you're hungry" in page
    assert "of 1,200" not in page and "diet-totals" not in page
