# Telegram `/list`: a summary, plant buttons and person lookup

## Problem

`/list` prints one line per subscriber: name, every plant, language. At 20 to 25 subscribers that is a long message
that is hard to read, and it answers the admin's usual questions badly: how many people are there, and how many
follow each plant?

## What changes

`/list` becomes three views. All are admin-only, as `/list` is today.

| Admin does | Bot shows |
| --- | --- |
| `/list` | The total, the count per plant, and a button per plant |
| Taps a plant button | The names of who follows that plant |
| `/list <name>` | That subscriber's full details, or a choice if several match |

### Summary: `/list`

```
Subscribers: 25

Hadera: 12
Ashkelon: 9
Sorek: 7
Ashdod: 4

[ Hadera ]   [ Ashkelon ]
[ Sorek  ]   [ Ashdod   ]
```

- Plants are ordered by follower count, highest first; ties go by display name.
- Plants with no followers are left out, both from the text and from the buttons.
- Buttons are laid out two to a row, in the same order as the text.
- The total counts each active subscription once, and a group counts as one. A subscriber following several plants
  counts under each, so the plant counts can add up to more than the total.
- Lines use `Hadera: 12`, not aligned columns: Telegram's font does not keep columns aligned, least of all in RTL.
- With no subscribers, the bot sends `bot.list_empty` as it does today, with no buttons.

### Plant: tapping a button

A new message, so the summary stays on screen and several plants can be tapped in turn:

```
Hadera: 12
Avi, Dana, Noa, Plant ops
```

Names are sorted and joined with the language's separator. The list is read when the button is tapped, so an old
button shows the current names. If nobody follows the plant any more, or the plant is unknown, the toast is
`bot.expired`.

### Person: `/list <name>`

The search text is everything after `/list`, so `/list Dana Cohen` searches for "Dana Cohen". It is trimmed and
matched case-insensitively against any part of the name, among active subscribers only.

**One match** shows the details:

```
Dana
Plants: Hadera, Ashkelon
Language: עברית
Joined: 2026-10-14 (signed up themselves)
Last report: 2026-11-05
```

- `Joined` is the date part of `created_at`, followed by "signed up themselves" (`added_by` = `self`) or "added by
  the admin" (`added_by` = `admin`).
- `Last report` is `last_sent`, or "none yet" when it is empty.
- The Telegram chat id (`address`) is left out: it means nothing to the admin. `dbw subscribers list` on the VM still
  shows it.

**Several matches** ask which one, with a button per person sorted by name. Tapping one shows the details above as a
new message. The search is not repeated: the subscriber id travels on the button. If that subscriber has left, the
toast is `bot.expired`.

**No match** answers `bot.list_no_match`, quoting the search text, and sends no buttons.

## Implementation

All in `dbw/bot.py` and the three locale files, following the existing patterns.

- **`handle`:** passes the text after the command to `admin_list`, for `/list` only. `/add` and `/remove` keep their
  `(chat, user)` call.
- **`admin_list(chat, user, query)`:** sends the summary when `query` is empty, otherwise runs the search.
- **Buttons:** stateless, like `rm:<id>`. `lp:<plant_id>` shows a plant and `lu:<subscriber_id>` shows a person.
  `on_button` routes both to a new `admin_list_button`, which refuses non-admins with `bot.admin_only` and leaves the
  chat's open conversation untouched. Refusing in this one function is the same check `admin_button` makes.
- **Matching:** a small method on `Bot`, comparing with `str.casefold()`.
- **New strings** in `en`, `he` and `ar`: `bot.list_total`, `bot.list_plant`, `bot.list_who`, `bot.list_pick`,
  `bot.list_no_match`, `bot.list_person`, `bot.list_joined_self`, `bot.list_joined_admin`, `bot.list_no_report`.
  Names and search text go in as parameters, so RTL isolates apply as usual.
- **Removed string:** `bot.list_line`, once nothing uses it.
- **Changed wording:** `bot.admin_help` and `bot.cmd_list`, in all three languages, so they describe the summary and
  `/list <name>`. The `docs/telegram.md` row for `/list` changes to match. `tests/test_bot_runtime.py` compares the
  menu with `bot.cmd_list` by code, so it needs no change.

## Out of scope

- Changes to `/add`, `/remove` or `dbw subscribers list`.
- Editing a subscriber from the details view.
- Search by plant name, or any fuzzy matching beyond "contains".
- `/ list` with a space: Telegram treats `/list` with no space as the command.
- Deploying to the VM, which is a separate step after this is merged.

## Testing

Offline, in `tests/test_bot_admin.py`, using the existing `http` fixture. The old "shows everyone" test is replaced.

- Summary: total, counts, order including ties, plants without followers left out, and buttons in the same order.
- A subscriber on two plants counts once in the total and once under each plant.
- With no subscribers: `bot.list_empty` and no buttons.
- Plant button: sorted names; a plant nobody follows any more gives `bot.expired`; a non-admin gets `bot.admin_only`.
- Search: one match shows the details; matching is case-insensitive and on part of a name; a two-word name works;
  Hebrew names match; a removed subscriber is not found.
- Several matches show one button each, and tapping one shows the details. A stale button gives `bot.expired`.
- No match gives `bot.list_no_match`.
- Details: the `self` and `admin` wording, and `last_sent` both set and empty.
- `/list Dana` from a non-admin gets `bot.admin_only`.
- An open conversation survives an `lp:` or `lu:` tap.
- `tests/test_i18n.py` keeps the three locale files in step.
