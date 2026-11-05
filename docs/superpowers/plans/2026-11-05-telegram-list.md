# Telegram `/list` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.
> Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the `/list` wall of text with a summary, plant buttons and `/list <name>`.

**Architecture:** All logic stays in `Bot` (`dbw/bot.py`). Buttons are stateless like `rm:<id>`: `lp:<plant_id>` and
`lu:<subscriber_id>`, routed by `on_button` to `admin_list_button`. Spec:
`docs/superpowers/specs/2026-11-05-telegram-list-design.md`.

**Tech Stack:** Python 3.12, pytest, the offline `http` fixture, `dbw/locales/*.json`.

**Baseline:** 2 tests fail before this work and are unrelated: `test_main_run_end_to_end_with_fakes` and
`test_codex_link_is_a_relative_symlink_to_the_skill_folder`.

---

### Task 1: Strings

**Files:** Modify `dbw/locales/en.json`, `he.json`, `ar.json`.

- [ ] Replace `bot.list_line` with these keys; the `he` and `ar` values use each file's existing words for plants
      and language (`bot.confirm`).

```json
"bot.list_total": "Subscribers: {n}",
"bot.list_plant": "{plant}: {n}",
"bot.list_who": "{plant}: {n}\n{names}",
"bot.list_pick": "Who do you want to see?",
"bot.list_no_match": "No subscriber matches {query}.",
"bot.list_person": "{name}\nPlants: {plants}\nLanguage: {language}\nJoined: {date} ({how})\nLast report: {last}",
"bot.list_joined_self": "signed up themselves",
"bot.list_joined_admin": "added by the admin",
"bot.list_no_report": "none yet",
```

- [ ] Change `bot.admin_help` and `bot.cmd_list` so they describe the numbers and `/list <name>`.
- [ ] Run: `.venv/Scripts/python -m pytest tests/test_i18n.py -q`. Expected: PASS.

### Task 2: Tests

**Files:** Modify `tests/test_bot_admin.py`.

- [ ] Replace `test_list_shows_everyone_or_says_nobody` with the cases in the spec's Testing section.
- [ ] Run: `.venv/Scripts/python -m pytest tests/test_bot_admin.py -q`. Expected: the new tests FAIL.

### Task 3: Bot

**Files:** Modify `dbw/bot.py`.

- [ ] In `handle`, send `/list` to `self.admin_list(chat, user, " ".join(text.split()[1:]))`.
- [ ] In `on_button`, route `lp` and `lu` to `admin_list_button`.
- [ ] Rewrite `admin_list(chat, user, query="")`, and add `list_search`, `person` and `admin_list_button`.
- [ ] Run: `.venv/Scripts/python -m pytest tests/test_bot_admin.py -q`. Expected: PASS.

### Task 4: Docs and full run

**Files:** Modify `docs/telegram.md`, and the module docstring of `dbw/bot.py` if it needs it.

- [ ] Update the `/list` row in `docs/telegram.md`.
- [ ] Run: `.venv/Scripts/python -m pytest -q`. Expected: only the 2 baseline failures.
