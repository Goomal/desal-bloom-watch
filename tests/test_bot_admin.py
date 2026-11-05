"""dbw/bot.py: the admin's /add, /remove, /list and the [Remove] button. Offline."""
import pytest

from dbw import subscribers as subs
from test_bot import ADMIN, DANA, b, buttons, calls, last_text, msg, path, sent, sign_up, t, tap, toast  # noqa: F401
from test_telegram import http  # noqa: F401

GROUP = -100222


@pytest.mark.parametrize("cmd", ["/add", "/list"])
def test_admin_commands_are_refused_to_others(b, http, cmd):
    b.handle(msg(cmd))
    assert last_text(http) == t("en", "bot.admin_only")


def people(b):
    """Dana on two plants, Avi and Daniel on one: Hadera 2, Ashkelon 1, Ashdod 1."""
    sign_up(b, lang="he", name="Dana Cohen", plants=("hadera", "ashkelon"))
    sign_up(b, lang="en", name="Avi", plants=("hadera",), chat=222)
    sign_up(b, lang="en", name="Daniel", plants=("ashdod",), chat=223)


def test_list_says_when_nobody_is_subscribed(b, http):
    b.handle(msg("/list", chat=ADMIN))
    assert last_text(http, ADMIN) == t("en", "bot.list_empty") and "reply_markup" not in sent(http)


def test_list_counts_people_and_plants_busiest_first_then_by_name(b, http):
    people(b)
    b.handle(msg("/list", chat=ADMIN))
    assert last_text(http, ADMIN) == "Subscribers: 3\n\nHadera: 2\nAshdod (Mekorot): 1\nAshkelon: 1"  # Dana counts once in the total
    assert buttons(sent(http)) == ["lp:hadera", "lp:ashdod", "lp:ashkelon"]
    assert [len(row) for row in sent(http)["reply_markup"]["inline_keyboard"]] == [2, 1]


def test_a_plant_button_names_its_followers_in_a_new_message(b, http):
    people(b)
    b.handle(msg("/list", chat=ADMIN))
    edits = len(calls(http, "editMessageText"))
    b.handle(tap("lp:hadera", chat=ADMIN))
    assert last_text(http, ADMIN) == "Hadera: 2\nAvi, Dana Cohen"
    assert len(calls(http, "editMessageText")) == edits  # the summary stays on screen


@pytest.mark.parametrize("data", ["lp:eilat", "lp:nowhere", "lu:9999", "lu:x"])
def test_a_stale_list_button_is_expired(b, http, data):
    people(b)
    b.handle(tap(data, chat=ADMIN))
    assert toast(http) == t("en", "bot.expired")


@pytest.mark.parametrize("data", ["lp:hadera", "lu:1"])
def test_only_the_admin_can_press_the_list_buttons(b, http, data):
    people(b)
    b.handle(tap(data, chat=222))
    assert toast(http) == t("en", "bot.admin_only")


def test_list_buttons_leave_an_open_conversation_alone(b, http):
    people(b)
    b.handle(msg("/add", chat=ADMIN))
    b.handle(tap("lp:hadera", chat=ADMIN))
    assert subs.get_conversation(b.conn, "telegram", str(ADMIN))[0] == "add"


@pytest.mark.parametrize("query", ["Dana Cohen", "dana  cohen", "COHEN"])
def test_list_finds_one_person_by_any_part_of_the_name(b, http, query):
    people(b)
    b.handle(msg(f"/list {query}", chat=ADMIN))
    s = next(s for s in subs.active(b.conn) if s.name == "Dana Cohen")
    assert last_text(http, ADMIN) == (f"Dana Cohen\nPlants: Hadera, Ashkelon\nLanguage: עברית\n"
                                      f"Joined: {s.created_at[:10]} (signed up themselves)\nLast report: none yet")


def test_list_shows_the_last_report_and_who_added_them(b, http):
    from datetime import date
    b.handle(msg("hi", chat=333, name="Noa"))
    b.handle(msg("/add", chat=ADMIN))
    for u in (tap("add:333", chat=ADMIN), tap("p:hadera", chat=ADMIN), tap("p:done", chat=ADMIN),
              tap("lang:en", chat=ADMIN), tap("ok:yes", chat=ADMIN)):
        b.handle(u)
    (s,) = subs.active(b.conn)
    subs.mark_sent(b.conn, s.id, date(2026, 11, 5))
    b.handle(msg("/list noa", chat=ADMIN))
    assert last_text(http, ADMIN).endswith("(added by the admin)\nLast report: 2026-11-05")


def test_list_finds_a_hebrew_name(b, http):
    sign_up(b, name="דנה כהן", plants=("hadera",))
    b.handle(msg("/list דנה", chat=ADMIN))
    assert last_text(http, ADMIN).startswith("דנה כהן\n")


def test_list_asks_which_person_when_several_match(b, http):
    people(b)
    b.handle(msg("/list dan", chat=ADMIN))
    by_name = {s.name: s.id for s in subs.active(b.conn)}
    assert last_text(http, ADMIN) == t("en", "bot.list_pick")
    assert buttons(sent(http)) == [f"lu:{by_name['Dana Cohen']}", f"lu:{by_name['Daniel']}"]
    b.handle(tap(f"lu:{by_name['Daniel']}", chat=ADMIN))
    assert last_text(http, ADMIN).startswith("Daniel\nPlants: Ashdod (Mekorot)\n")


def test_list_says_when_no_name_matches(b, http):
    people(b)
    b.handle(msg("/list zzz", chat=ADMIN))
    assert last_text(http, ADMIN) == t("en", "bot.list_no_match", query="zzz") and "reply_markup" not in sent(http)


def test_list_does_not_find_someone_who_left(b, http):
    people(b)
    subs.remove(b.conn, next(s.id for s in subs.active(b.conn) if s.name == "Avi"))
    b.handle(msg("/list avi", chat=ADMIN))
    assert last_text(http, ADMIN) == t("en", "bot.list_no_match", query="avi")


def test_a_person_button_expires_when_they_leave(b, http):
    people(b)
    s = next(s for s in subs.active(b.conn) if s.name == "Avi")
    subs.remove(b.conn, s.id)
    b.handle(tap(f"lu:{s.id}", chat=ADMIN))
    assert toast(http) == t("en", "bot.expired")


def test_list_with_a_name_is_refused_to_others(b, http):
    b.handle(msg("/list Dana"))
    assert last_text(http) == t("en", "bot.admin_only")


def test_admin_adds_a_contact_who_is_then_told(b, http):
    b.handle(msg("hello", chat=333, name="Noa"))  # Noa messaged the bot once
    b.handle(msg("/add", chat=ADMIN))
    assert buttons(sent(http)) == ["add:here", "add:333"]  # "This chat" (the admin), then Noa; not the admin twice
    for u in (tap("add:333", chat=ADMIN), tap("p:ashkelon", chat=ADMIN), tap("p:done", chat=ADMIN)):
        b.handle(u)
    assert sent(http)["text"] == "Choose a language · בחרו שפה · اختر اللغة"
    b.handle(tap("lang:he", chat=ADMIN))
    assert last_text(http, ADMIN) == t("en", "bot.confirm", name="Noa", plants=["Ashkelon"], language="עברית")
    b.handle(tap("ok:yes", chat=ADMIN))
    (s,) = subs.active(b.conn)
    assert (s.address, s.name, s.plants, s.language, s.added_by) == ("333", "Noa", ("ashkelon",), "he", "admin")
    assert last_text(http, ADMIN) == t("en", "bot.admin_added", name="Noa")
    assert last_text(http, 333) == t("he", "bot.subscribed")
    assert subs.get_conversation(b.conn, "telegram", "333") is None  # her own "hello" sign-up is closed


def test_admin_adds_a_group_from_inside_it(b, http):
    b.handle(msg("/add", chat=GROUP, user=ADMIN, type="supergroup", name="Plant ops"))
    assert buttons(sent(http))[0] == "add:here"
    for u in (tap("add:here", chat=GROUP, user=ADMIN), tap("p:hadera", chat=GROUP, user=ADMIN),
              tap("p:done", chat=GROUP, user=ADMIN), tap("lang:en", chat=GROUP, user=ADMIN),
              tap("ok:yes", chat=GROUP, user=ADMIN)):
        b.handle(u)
    (s,) = subs.active(b.conn)
    assert (s.address, s.name) == (str(GROUP), "Plant ops")


def test_a_group_member_cannot_use_the_admins_buttons(b, http):
    b.handle(msg("/add", chat=GROUP, user=ADMIN, type="supergroup", name="Plant ops"))
    b.handle(tap("add:here", chat=GROUP, user=5))
    assert toast(http) == t("en", "bot.expired") and subs.get_conversation(b.conn, "telegram", str(GROUP))[0] == "add"


def test_add_lists_nobody_already_subscribed(b, http):
    sign_up(b)
    b.handle(msg("/add", chat=ADMIN))
    assert "add:111" not in buttons(sent(http))


def test_adding_someone_already_subscribed_says_so(b, http):
    b.handle(msg("hi", chat=333, name="Noa"))
    b.handle(msg("/add", chat=ADMIN))
    sign_up(b, chat=333, name="Noa")  # Noa signs up herself while the admin's list is open
    b.handle(tap("add:333", chat=ADMIN))
    assert last_text(http, ADMIN) == t("en", "bot.already", name="Noa")


def test_remove_asks_then_removes_and_tells_the_person(b, http):
    sign_up(b)
    s = subs.active(b.conn)[0]
    b.handle(msg("/remove", chat=ADMIN))
    assert buttons(sent(http)) == [f"rm:{s.id}"]
    b.handle(tap(f"rm:{s.id}", chat=ADMIN))
    assert buttons(sent(http)) == [f"rmok:{s.id}", "rmno"]
    b.handle(tap(f"rmok:{s.id}", chat=ADMIN))
    assert subs.active(b.conn) == []
    assert last_text(http, DANA) == t("he", "bot.removed_by_admin")
    assert last_text(http, ADMIN) == t("en", "bot.admin_removed", name="Dana")


def test_the_remove_button_on_the_new_subscriber_note_works(b, http):
    sign_up(b)
    s = subs.active(b.conn)[0]
    b.handle(tap(f"rm:{s.id}", chat=ADMIN))
    b.handle(tap(f"rmok:{s.id}", chat=ADMIN))
    assert subs.active(b.conn) == []


def test_a_stale_remove_button_is_expired(b, http):
    sign_up(b)
    s = subs.active(b.conn)[0]
    b.handle(msg("/stop"))
    b.handle(tap("stop:yes"))
    b.handle(tap(f"rmok:{s.id}", chat=ADMIN))
    assert toast(http) == t("en", "bot.expired")


def test_only_the_admin_can_press_remove(b, http):
    sign_up(b)
    s = subs.active(b.conn)[0]
    b.handle(tap(f"rmok:{s.id}", chat=DANA))
    assert len(subs.active(b.conn)) == 1 and toast(http) == t("he", "bot.admin_only")


def test_remove_with_nobody_subscribed(b, http):
    b.handle(msg("/remove", chat=ADMIN))
    assert last_text(http, ADMIN) == t("en", "bot.list_empty")
