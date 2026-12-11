import pytest

from gym_tracker import auth


@pytest.mark.parametrize("name", ["sam", "Gautam", "a.b-c_d", "x" * 30, "007"])
def test_good_usernames(name):
    errors = {}
    assert auth.check_username(f"  {name}  ", errors) == name
    assert errors == {}


@pytest.mark.parametrize(
    "name, message",
    [
        ("", "Choose a username."),
        ("ab", "Use at least 3 characters."),
        ("x" * 31, "Use 30 characters or fewer."),
        ("sam smith", "Use only letters"),
        ("..", "Use at least 3 characters."),
        ("...", "Use only letters"),
        ("-sam", "Use only letters"),
        ("sam/../x", "Use only letters"),
        ("<script>", "Use only letters"),
        ("sám", "Use only letters"),
    ],
)
def test_bad_usernames(name, message):
    errors = {}
    assert auth.check_username(name, errors) is None
    assert errors["username"].startswith(message)


def test_username_key_ignores_capitals_and_spaces():
    assert auth.username_key("  Sam ") == "sam"


def check(password, confirm=None, username="lifter"):
    errors = {}
    result = auth.check_new_password(password, password if confirm is None else confirm, errors, username=username)
    return result, errors


def test_a_good_password():
    assert check("correct horse battery") == ("correct horse battery", {})


@pytest.mark.parametrize(
    "password, message",
    [
        ("", "Choose a password."),
        ("        ", "Choose a password."),
        ("short", "Use at least 8 characters."),
        ("x" * 129, "Use 128 characters or fewer."),
        ("password", "That password is too easy to guess."),
        ("PASSWORD1", "That password is too easy to guess."),
        ("12345678", "That password is too easy to guess."),
        ("aaaaaaaaaaaa", "That password is too easy to guess."),
        ("LIFTER12", None),  # fine: not the same as the username
    ],
)
def test_password_rules(password, message):
    result, errors = check(password)
    if message is None:
        assert result == password and errors == {}
    else:
        assert result is None
        assert errors["password"].startswith(message)


def test_the_password_cant_be_the_username():
    result, errors = check("Lifter123", username="lifter123")
    assert result is None and errors["password"] == "Don't use your username as your password."


def test_the_two_passwords_must_match():
    result, errors = check("correct horse battery", confirm="correct horse batter")
    assert result is None
    assert "don't match" in errors["confirm"]


def test_field_names_can_be_chosen():
    errors = {}
    auth.check_new_password("short", "short", errors, field="new_password", confirm_field="confirm_password")
    assert list(errors) == ["new_password"]


def test_hashing_and_checking():
    stored = auth.hash_password("correct horse battery", "pbkdf2:sha256:1000")
    assert stored.startswith("pbkdf2:sha256:1000$")
    assert "correct horse battery" not in stored
    assert auth.check_password(stored, "correct horse battery")
    assert not auth.check_password(stored, "correct horse batterY")
    assert auth.hash_password("same", "pbkdf2:sha256:1000") != auth.hash_password("same", "pbkdf2:sha256:1000")


def test_the_strong_setting_is_the_default():
    assert auth.HASH_METHOD == "pbkdf2:sha256:600000"
    assert not auth.needs_rehash("pbkdf2:sha256:600000$salt$hash")
    assert auth.needs_rehash("pbkdf2:sha256:1000$salt$hash")
    assert auth.needs_rehash("scrypt:32768:8:1$salt$hash")


def test_passwords_typed_differently_are_the_same_password():
    # A ligature and its two letters, as different keyboards might send them.
    stored = auth.hash_password("ofﬁce workout", "pbkdf2:sha256:1000")
    assert auth.check_password(stored, "office workout")


@pytest.mark.parametrize("stored", ["!", "", "nonsense", "pbkdf2:sha256:x$a$b", "md5$a$b"])
def test_unreadable_hashes_never_match(stored):
    assert auth.check_password(stored, "anything") is False


def test_lockout_after_five_failures_in_fifteen_minutes():
    assert auth.lockout_remaining([], now=1000) == 0
    assert auth.lockout_remaining([100, 200, 300, 400], now=500) == 0
    # Five failures: locked until the oldest is 15 minutes old.
    assert auth.lockout_remaining([100, 200, 300, 400, 500], now=600) == pytest.approx(100 + 900 - 600)
    assert auth.lockout_remaining([100, 200, 300, 400, 500], now=1000) == 0
    # Failures older than the window don't count.
    assert auth.lockout_remaining([-1000, 200, 300, 400, 500], now=600) == 0
    # With more than five, it unlocks once only four are left in the window.
    assert auth.lockout_remaining([100, 200, 300, 400, 500, 550], now=600) == pytest.approx(200 + 900 - 600)


@pytest.mark.parametrize("seconds, text", [(1, "1 minute"), (60, "1 minute"), (61, "2 minutes"), (899, "15 minutes")])
def test_wait_text(seconds, text):
    assert auth.wait_text(seconds) == text
