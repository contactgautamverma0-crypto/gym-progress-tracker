"""Stories and posts: who can see them, sharing, reacting, commenting, reporting and blocking."""

import io
import re
import time

import pytest
from conftest import TODAY

from gym_tracker import __main__ as command
from gym_tracker import db, feed, pictures, posts

NOW = 1_800_000_000.0


def text(response):
    return response.get_data(as_text=True)


def jpeg(width=900, height=1125, size=2000):
    """Enough of a JPEG for its size to be read."""
    start = b"\xff\xd8\xff\xc0\x00\x11\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big")
    return start + b"\x03" + bytes(max(0, size - len(start) - 1))


@pytest.fixture
def now(monkeypatch):
    """The time, which tests can move on."""
    at = [NOW]
    monkeypatch.setattr(feed, "clock", lambda: at[0])
    return at


@pytest.fixture
def conn(app):
    conn = db.connect(app.config["DATABASE"])
    yield conn
    conn.close()


def turn_on(person, age="25"):
    return person.post("/feed/join", {"answer": "yes", "age": age, "agree": "1"}, follow_redirects=True)


def befriend(one, two, names=("lifter", "friend")):
    one.post("/sharing", {"username": names[1]})
    two.post("/sharing", {"username": names[0]})


@pytest.fixture
def pair(browser, make_browser, now):
    """You and a friend, both with stories and posts on."""
    friend = make_browser("friend")
    befriend(browser, friend)
    turn_on(browser)
    turn_on(friend)
    return browser, friend


def share(person, picture=None, **form):
    data = {"post": "1", "title": "Leg day", "caption": "Quads are gone", **form}
    data["picture"] = (io.BytesIO(picture if picture is not None else jpeg()), "photo.jpg")
    return person.post("/feed/share", data, content_type="multipart/form-data", headers={"Accept": "application/json"})


# --- turning it on ---


def test_you_have_to_be_16_and_agree(browser, now, conn):
    assert browser.get("/feed").headers["Location"] == "/feed/join"
    page = text(browser.post("/feed/join", {"answer": "yes", "age": "20"}))
    assert "Tick the box" in page
    page = text(browser.post("/feed/join", {"answer": "yes", "age": "abc", "agree": "1"}))
    assert "Enter your age in years" in page
    page = text(browser.post("/feed/join", {"answer": "yes", "age": "15", "agree": "1"}))
    assert "for people 16 and over" in page and "Turn on</button>" not in page
    # That's the answer from now on, whatever they try next.
    assert share(browser, age="30", agree="1").status_code == 400
    assert "for people 16 and over" in text(turn_on(browser, age="30"))
    assert posts.count_by(conn, 1) == 0
    assert "data-photo-friends" not in text(browser.get("/photo"))


def test_saying_no_hides_the_invitation(browser, make_browser, now):
    friend = make_browser("friend")
    assert "New: stories and posts" not in text(browser.get("/"))  # nobody to share with yet
    befriend(browser, friend)
    assert "New: stories and posts" in text(browser.get("/"))
    browser.post("/feed/join", {"answer": "no"})
    assert "New: stories and posts" not in text(browser.get("/"))
    assert "Turn them on" in text(browser.get("/sharing"))
    assert "Stories and posts are on." in text(turn_on(browser))


def test_the_first_share_can_turn_it_on(browser, now):
    answer = share(browser)
    assert answer.status_code == 400 and "age" in answer.get_json()["error"]
    assert share(browser, age="30", agree="1").get_json() == {"next": "/feed"}


# --- who sees what ---


def test_friends_see_a_post_and_nobody_else_does(pair, make_browser):
    you, friend = pair
    stranger, one_way = make_browser("stranger"), make_browser("oneway")
    you.post("/sharing", {"username": "oneway"})  # they don't share back
    for person in (stranger, one_way):
        turn_on(person)
    assert share(you).get_json() == {"next": "/feed"}
    for person in (you, friend):
        page = text(person.get("/feed"))
        assert "Quads are gone" in page and "leg day" in page
        picture = person.get("/posts/1/picture")
        assert picture.mimetype == "image/jpeg" and "private" in picture.headers["Cache-Control"]
    assert "From your friends" in text(friend.get("/")) or "Start with your first set" in text(friend.get("/"))
    for person in (stranger, one_way):
        assert "Quads are gone" not in text(person.get("/feed"))
        assert person.get("/posts/1/picture").status_code == 404
        assert person.get("/posts/1").headers["Location"] == "/"
        for path, form in (("react", {"kind": "fire"}), ("comment", {"body": "hi"}), ("delete", {}), ("seen", {})):
            person.post(f"/posts/1/{path}", form)
        assert person.get("/report/post/1").status_code == 303
    page = text(you.get("/posts/1"))
    assert "No comments yet." in page and 'aria-pressed="true"' not in page


def test_it_ends_when_the_sharing_does(pair):
    you, friend = pair
    share(you)
    share(you, story="1", post="")
    assert friend.get("/posts/1/picture").status_code == 200
    friend.post("/sharing/stop", {"username": "lifter"})
    assert friend.get("/posts/1/picture").status_code == friend.get("/posts/2/picture").status_code == 404
    assert "Quads" not in text(friend.get("/feed"))


def test_being_logged_out_shows_nothing(pair, app):
    share(pair[0])
    assert app.test_client().get("/posts/1/picture").status_code == 302


# --- sharing ---


@pytest.mark.parametrize(
    "picture",
    [
        b"",
        b"<svg onload=alert(1)>",
        jpeg(100, 100),
        jpeg(1200, 1500),
        jpeg(900, 3000),
        jpeg(size=pictures.POST_MOST_BYTES + 1),
    ],
)
def test_only_a_sensible_jpeg_can_be_shared(pair, picture):
    answer = share(pair[0], picture)
    assert answer.status_code in (303, 400)
    assert "Nothing here yet" in text(pair[0].get("/feed"))


def test_a_share_needs_somewhere_to_go(pair):
    assert "Pick your story" in share(pair[0], post="").get_json()["error"]


def test_there_is_a_limit_for_a_day(pair, now, monkeypatch):
    monkeypatch.setattr(posts, "MOST_A_DAY", 2)
    you, _ = pair
    assert share(you, story="1").status_code == 200  # that's two
    assert "which is the most" in share(you).get_json()["error"]
    now[0] += 90000
    assert share(you).status_code == 200
    monkeypatch.setattr(posts, "ROOM", 10)
    assert "no room" in share(you).get_json()["error"]


def test_words_are_shown_as_words(pair):
    you, friend = pair
    share(you, caption="<script>alert(1)</script>" + "a" * 400, title="<b>Legs</b>")
    page = text(friend.get("/posts/1"))
    assert "<script>alert(1)" not in page and "&lt;script&gt;" in page and "<b>legs" not in page
    friend.post("/posts/1/comment", {"body": "<img src=x>  \n two   spaces" + "b" * 900})
    page = text(you.get("/posts/1"))
    assert "&lt;img src=x&gt; two spaces" in page and "b" * 301 not in page


def test_older_posts_are_on_the_next_page(pair):
    you, friend = pair
    for number in range(12):
        share(you, caption=f"Post number {number}.")
    page = text(friend.get("/feed"))
    assert "number 11." in page and "number 2." in page and "number 1." not in page
    older = re.search(r'href="(/feed\?before=\d+)"', page).group(1)
    assert "number 0." in text(friend.get(older))
    assert "friend's posts" not in text(friend.get("/feed?by=nobody"))
    assert "number 11." in text(friend.get("/feed?by=lifter"))
    assert "number 11." not in text(friend.get("/feed?by=friend"))


# --- records ---


def test_a_record_is_only_shared_if_you_say_so(pair):
    you, friend = pair
    you.log(exercise="Bench press", weight="75", reps="10", session_date="2026-12-01")
    you.log(exercise="Bench press", weight="80", reps="10", session_date=str(TODAY))
    page = text(you.get("/"))
    assert "New record on <strong>Bench press</strong>: 80 kg &times; 10." in page and "with friend?" in page
    assert "80 kg" not in text(friend.get("/feed"))
    you.post("/feed/record", {})
    page = text(friend.get("/feed"))
    assert "80 kg × 10" in page and "+6.7 kg" in page  # 106.7 beat 100
    assert "New record on" not in text(you.get("/"))
    you.log(exercise="Bench press", weight="82.5", reps="10", session_date=str(TODAY))
    you.post("/feed/record", {"skip": "1"})
    assert "New record on" not in text(you.get("/")) and "82.5 kg" not in text(friend.get("/feed"))


def test_only_todays_records_with_a_friend_to_tell(browser, now):
    turn_on(browser)
    browser.log(exercise="Bench press", weight="75", reps="10", session_date="2026-12-01")
    browser.log(exercise="Bench press", weight="80", reps="10", session_date=str(TODAY))
    assert "New record on <strong>" not in text(browser.get("/"))
    browser.log(exercise="Squat", weight="75", reps="10", session_date="2026-11-01")
    browser.log(exercise="Squat", weight="80", reps="10", session_date="2026-12-01")  # an old workout
    browser.post("/feed/record", {})
    assert "Squat" not in text(browser.get("/feed"))


# --- stories ---


def test_a_story_lasts_a_day(pair, now, conn):
    you, friend = pair
    assert share(you, story="1", post="").get_json() == {"next": "/"}
    friend.log(exercise="Row", weight="50", reps="5")
    home = text(friend.get("/"))
    assert 'href="/stories/lifter"' in home and ", new" in home
    assert "Quads are gone" not in text(friend.get("/feed"))  # it isn't a post
    page = text(friend.get("/stories/lifter"))
    assert "Just now, 24 hours left" in page and "Quads are gone" in page
    friend.post("/posts/1/seen", {})
    assert ", seen" in text(friend.get("/"))
    now[0] += 23.5 * 3600
    assert "30 min left" in text(friend.get("/stories/lifter"))
    now[0] += 3600
    assert friend.get("/stories/lifter").headers["Location"] == "/"
    assert friend.get("/posts/1/picture").status_code == 404
    text(friend.get("/"))
    for table in ("posts", "post_pictures", "story_views"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table


def test_only_you_see_who_watched_and_the_replies(pair, make_browser):
    you, friend = pair
    third = make_browser("third")
    befriend(you, third, ("lifter", "third"))
    befriend(friend, third, ("friend", "third"))
    turn_on(third)
    share(you, story="1", post="")
    friend.post("/posts/1/seen", {})
    friend.post("/posts/1/react", {"kind": "fire"})
    friend.post("/posts/1/comment", {"body": "Huge session"})
    page = text(you.get("/stories/lifter"))
    assert "Seen by 1, 1 reply" in page and "Huge session" in page
    assert "You said: Huge session" in text(friend.get("/stories/lifter"))
    page = text(third.get("/stories/lifter"))
    assert "Huge session" not in page and "Seen by" not in page


def test_the_next_story_is_someone_elses_new_one(pair, make_browser, now):
    you, friend = pair
    third = make_browser("third")
    befriend(you, third, ("lifter", "third"))
    turn_on(third)
    share(friend, story="1", post="")
    now[0] += 60
    share(third, story="1", post="")
    page = text(you.get("/stories/third"))  # the newest is first
    assert 'data-after="/stories/friend"' in page
    you.post("/posts/1/seen", {})
    assert 'data-after="/"' in text(you.get("/stories/third"))


# --- reactions and comments ---


def test_reacting_changing_it_and_taking_it_back(pair):
    you, friend = pair
    share(you)

    def react(kind):
        return friend.post("/posts/1/react", {"kind": kind}, headers={"Accept": "application/json"}).get_json()

    assert react("fire") == {"mine": "fire", "counts": {"fire": 1}}
    assert react("strong") == {"mine": "strong", "counts": {"strong": 1}}
    you.post("/posts/1/react", {"kind": "strong"})
    assert react("strong") == {"mine": None, "counts": {"strong": 1}}
    assert "error" in react("<b>")


def test_comments_and_who_can_delete_them(pair, make_browser, now):
    you, friend = pair
    third = make_browser("third")
    befriend(you, third, ("lifter", "third"))
    turn_on(third)
    share(you)
    friend.post("/posts/1/comment", {"body": "Nice one"})
    third.post("/posts/1/comment", {"body": "Agreed"})
    friend.post("/posts/1/comment", {"body": "   "})
    page = text(third.get("/posts/1"))  # they aren't friends with each other, but you are with both
    assert "Nice one" in page and page.count('class="comment"') == 2
    third.post("/comments/1/delete", {})
    assert "Nice one" in text(you.get("/posts/1"))
    you.post("/comments/1/delete", {})
    third.post("/comments/2/delete", {})
    assert "No comments yet." in text(you.get("/posts/1"))


def test_news_about_your_posts(pair, now):
    you, friend = pair
    you.log(exercise="Row", weight="50", reps="5")
    share(you)
    you.post("/posts/1/react", {"kind": "fire"})  # your own isn't news
    assert "home-feed__news" not in text(you.get("/"))
    now[0] += 60
    friend.post("/posts/1/react", {"kind": "clap"})
    assert "friend reacted" in text(you.get("/"))
    friend.post("/posts/1/comment", {"body": "Respect"})
    assert "friend reacted and commented" in text(you.get("/"))
    now[0] += 60
    assert you.get("/feed/news").headers["Location"] == "/notifications"
    page = text(you.get("/notifications"))
    assert "commented: Respect" in page and "reacted 👏 to your post" in page
    assert page.count("is-new") == 3  # and that they share with you now
    now[0] = max(now[0], time.time() + 1)
    assert you.post("/notifications/seen").status_code == 204
    assert "home-feed__news" not in text(you.get("/")) and "is-new" not in text(you.get("/notifications"))


# --- deleting, blocking and reporting ---


def test_only_you_can_delete_your_post(pair):
    you, friend = pair
    share(you)
    friend.post("/posts/1/delete", {})
    assert "Quads" in text(you.get("/feed"))
    assert "Post deleted." in text(you.post("/posts/1/delete", {}, follow_redirects=True))
    assert friend.get("/posts/1/picture").status_code == 404


def test_blocking_works_both_ways_until_its_undone(pair, make_browser):
    you, friend = pair
    third = make_browser("third")
    befriend(you, third, ("lifter", "third"))
    befriend(friend, third, ("friend", "third"))
    turn_on(third)
    share(you)
    share(third, caption="Third's post")
    friend.post("/posts/1/comment", {"body": "Rude words"})
    friend.post("/posts/2/comment", {"body": "Elsewhere"})
    assert "Blocked friend." in text(you.post("/people/friend/block", {}, follow_redirects=True))
    assert "Rude words" not in text(you.get("/posts/1"))
    assert "Elsewhere" not in text(you.get("/posts/2")) and "Elsewhere" in text(third.get("/posts/2"))
    assert friend.get("/posts/1/picture").status_code == 404
    assert "You can&#39;t share with lifter." in text(friend.post("/sharing", {"username": "lifter"}))
    assert "Unblock them below first." in text(you.post("/sharing", {"username": "friend"}))
    friend.post("/people/lifter/unblock", {})  # it isn't theirs to undo
    assert friend.get("/posts/1/picture").status_code == 404
    you.post("/people/friend/unblock", {})
    befriend(you, friend)
    assert friend.get("/posts/1/picture").status_code == 200


def test_reporting_and_what_happens_next(pair, app, capsys, tmp_path):
    you, friend = pair
    share(you, story="1", caption="Something bad")
    friend.post("/posts/1/comment", {"body": "Something worse"})
    assert "Pick what" in text(friend.post("/report/post/1", {"reason": "nope"}))
    assert friend.post("/report/post/1", {"reason": "mean"}).headers["Location"] == "/"
    assert "Something worse" in text(you.get("/report/comment/1"))
    you.post("/report/comment/1", {"reason": "other"})
    you.post("/report/post/1", {"reason": "mean"})  # your own can't be reported
    assert command.show_reports(app) == 0
    said = capsys.readouterr().out
    assert "a story or post by lifter" in said and "Something worse" in said and "Bullying" in said
    assert "Report 3" not in said
    assert (tmp_path / "reported" / "report-1.jpg").read_bytes() == jpeg()
    assert command.settle_report(app, 1, remove=True) == 0
    assert command.settle_report(app, 2, remove=False) == 0
    assert command.settle_report(app, 9, remove=True) == 1
    assert not (tmp_path / "reported" / "report-1.jpg").exists()
    assert you.get("/posts/1/picture").status_code == 404 and you.get("/posts/2/picture").status_code == 200
    command.show_reports(app)
    assert "Nothing has been reported." in capsys.readouterr().out


def test_report_and_block_together(pair):
    you, friend = pair
    share(you)
    page = text(friend.post("/report/post/1", {"reason": "fake", "block": "1"}, follow_redirects=True))
    assert "lifter is blocked" in page and friend.get("/posts/1/picture").status_code == 404


def test_turning_it_off_deletes_everything(pair, conn):
    you, friend = pair
    share(you, story="1")
    share(friend)
    you.post("/posts/3/comment", {"body": "Hi"})
    you.post("/feed/off", {})
    counts = {name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in ("posts", "comments")}
    assert counts == {"posts": 1, "comments": 0}
    assert you.get("/feed").headers["Location"] == "/feed/join"


# --- around the app ---


def test_posts_are_on_profiles(pair):
    you, friend = pair
    share(you, story="1")
    page = text(you.get("/people/lifter"))
    assert "Tap your picture to see your story" in page and 'href="/posts/1"' in page
    assert re.search(r"<dt>Posts</dt><dd>1</dd>.*<dt>Friends</dt><dd>1</dd>", page, re.S)
    page = text(friend.get("/people/lifter"))
    assert "lifter&#39;s posts" in page.replace("lifter's", "lifter&#39;s") and 'href="/stories/lifter"' in page
    assert re.search(r"<dt>Posts</dt><dd>1</dd>", page) and 'data-tab-panel="Posts"' in page


def test_the_photo_page_can_share_with_friends(pair):
    you, _ = pair
    you.log(exercise="Row", weight="50", reps="5")
    page = text(you.get("/photo"))
    assert "data-share-sheet" in page and "Only friends can see this: friend" in page
    assert "data-share-agree" not in page


@pytest.mark.parametrize(
    "seconds, words",
    [(5, "Just now"), (1200, "20 min ago"), (3 * 3600, "3 h ago"), (24 * 3600, "Yesterday"), (9 * 86400, None)],
)
def test_ago(app, now, seconds, words):
    with app.test_request_context("/", headers={"Cookie": "utc_offset=480"}):
        said = feed.ago(NOW - seconds)
        assert said == words if words else re.fullmatch(r"\d+ [A-Z][a-z]{2}", said)


def test_names():
    users = [db.User(n, name, "", TODAY) for n, name in enumerate(("Amy", "Ben", "Cal", "Dee", "Eve"))]
    assert [feed.names(users[:n]) for n in (0, 1, 2, 4, 5)] == [
        "",
        "Amy",
        "Amy and Ben",
        "Amy, Ben, Cal and Dee",
        "Amy, Ben, Cal and 2 more",
    ]


def test_a_version_12_database_gets_the_new_tables(tmp_path):
    path = tmp_path / "gym.db"
    conn = db.connect(path)
    db.create_user(conn, "lifter", "x", TODAY)
    for table in ("reports", "blocks", "story_views", "comments", "reactions", "post_pictures", "posts"):
        conn.execute(f"DROP TABLE {table}")
    conn.execute("PRAGMA user_version = 12")
    conn.commit()
    conn.close()
    conn = db.connect(path)
    post_id = posts.add(conn, 1, time.time(), caption="Still here")
    assert posts.find(conn, 1, post_id, time.time()).caption == "Still here"
    conn.close()
