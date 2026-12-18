# Datebook — Google Calendar, Microsoft 365, Fastmail and iCloud in Omarchy's clock

Click the clock and your actual week is there: every Google, Microsoft 365,
Fastmail and iCloud calendar you have, in one place, with a Join button when a meeting's about to
start.

![Datebook: your week, what's next, and a reminder you can join from](preview.png)

## What you get

Omarchy's clock opens a lovely month grid, but none of your appointments are
in it. So you keep a browser tab open for Google Calendar, another for
Outlook, and still miss the 2pm because neither one told you. This plugin
replaces the clock with a real calendar that knows about all of them.

**Everything in one view.** Sign in to a Google account and as many Microsoft
365 accounts as you have (work, a client's tenant, your own business), plus
Fastmail, iCloud or any other CalDAV server, and every calendar in them shows up
together, each in its own colour. Tick the
ones you care about and hide the rest.

![The month, with every calendar in it and what's next on the left](screenshots/1-month.png)

**Day, week, working week, month, year, and the next few days.** Switch with
the buttons or keys 1 to 6. The week shows meetings side by side when they
overlap, and a line for right now. The days view (key 6) starts at the day
you've picked, today unless you've stepped away, and shows that day and the
next few, so none of the screen goes on days already gone.

![A week, with the next meeting and its Join button in the corner](screenshots/2-week.png)

**It's two-way**, for every kind of account. Answer invitations with Accept, Maybe or Decline, and the
organiser gets your reply. Create events (with guests if you like), move
them, rename them, set them busy or free, delete them. Recurring meetings
work too: answer or rename the whole series, or just this one. If someone
changed the event since you last synced, it tells you instead of
overwriting their change.

**See who's coming.** Open any meeting and the guest list is there: who
said yes, maybe or no, and who hasn't answered yet, with the organiser
first. On your own meetings, add people or take them off right there; they
get the invitation or the cancellation when you save. Typing a name offers
people from your other events.

![An invitation, answered from the calendar](screenshots/3-invitation.png)

**Reminders you can join from.** A few minutes before a meeting, a
notification pops up. Click it and you're in the Teams, Zoom, Meet, Webex
or Proton Meet call. Busy? Snooze it for five minutes from the calendar.

![A reminder: click it to join](screenshots/5-reminder.png)

**Still Omarchy's clock when you want it.** One button folds it back to
Omarchy's own month, with just the day's appointments under it. One more
brings the full calendar back.

![Compact: Omarchy's month, and today's appointments](screenshots/4-compact.png)

**Private.** It talks straight to Google, Microsoft, Fastmail and iCloud from your machine.
There's no server in the middle, your sign-ins live in the system keyring,
and your events stay in your own cache. See [PRIVACY.md](PRIVACY.md).

**Works with** Google Calendar (personal or Workspace), Microsoft 365 work
or school accounts, Fastmail, iCloud, and other CalDAV servers. Personal Outlook.com
accounts aren't supported yet. You register your own (free) Google and
Microsoft app to sign in with: it takes about ten minutes, once, and the
steps are below. Fastmail and iCloud need only an app password.

## Install

```bash
omarchy plugin add https://github.com/jonspinks/omarchy-calendar
# Put it where the clock is, then take the clock off the bar.
omarchy plugin enable blacksheep.calendar --before omarchy.clock
omarchy plugin disable omarchy.clock
```

If the clock was your bar's centre anchor (Omarchy's default), make the
calendar the anchor instead, so the centre of the bar stays centred:

```bash
t=$(mktemp ~/.config/omarchy/shell.json.XXXXXX) \
  && jq '.bar.centerAnchor = "blacksheep.calendar"' ~/.config/omarchy/shell.json > "$t" \
  && mv "$t" ~/.config/omarchy/shell.json
```

Then sign in to your accounts (next section). Until you do, it's the clock
you had, with an empty calendar.

## Sign in

Everything goes through `calendar-ctl`, in the plugin's `scripts/` folder:

```bash
C=~/.config/omarchy/plugins/blacksheep.calendar/scripts/calendar-ctl
$C add-google Personal ~/Downloads/client_secret_*.json
$C add-microsoft Work --tenant <tenant-id> --client-id <app-id>
$C add-microsoft Client --tenant <tenant-id> --client-id <app-id>
$C add-fastmail Home you@fastmail.com
$C add-icloud Family you@icloud.com
$C sync
```

Google opens your browser to sign in. Microsoft shows a short code to enter
at microsoft.com/devicelogin. Fastmail and iCloud ask for an app password. The names
(`Personal`, `Work`, ...) are yours to choose; they're how accounts are
labelled in the calendar. Refresh tokens and passwords go in the GNOME
keyring (`secret-tool`), never on disk.

When a sign-in lapses (a work account's multi-factor sign-in expiring, a
password revoked), the calendar says so at the top of the panel, with a
**Sign in** button, and sends one notification you can click. Either runs
`calendar-ctl signin <name>`, which signs the account in again with the
details it was added with. For Microsoft, it shows the code and puts it
on your clipboard, then opens the sign-in page when you press Enter. Then
it syncs.

### Fastmail, iCloud and other CalDAV servers

Fastmail signs in with an app password, not your real one: Fastmail
Settings → Privacy & Security → Manage app passwords → New app password,
with access to **Calendars (CalDAV)**. `add-fastmail` asks for it (it isn't
echoed, and never goes on the command line), checks it, and saves it.

iCloud is the same with an app-specific password (your Apple ID password
won't work): appleid.apple.com → Sign-In and Security → App-Specific
Passwords. `add-icloud` takes your Apple ID and finds your calendars on
whichever iCloud server holds them.

Any other CalDAV server works the same way, given its address (the
calendar home, or just the server: it's asked where your calendars are):

```bash
$C add-caldav Nextcloud --url https://cloud.example.com/remote.php/dav/calendars/me/ --user me
```

These accounts are two-way like the others, on any calendar the server
lets you write to. The emails are the server's job: Fastmail and iCloud
(like most CalDAV servers) schedules on its side, so when you save an event with
guests it sends them the invitation, update or cancellation, and when you
answer an invitation it sends the organiser your reply. Datebook never
sends mail itself. Deleting someone else's invitation only takes it off
your calendar; decline it to tell them. A server that doesn't schedule
(Radicale, for one: Datebook asks each server once a day) only stores what
it's given, so there Datebook offers no Accept or Decline and no adding or
removing guests, and promises nobody an email: nobody would get one. Every
event on such a server can be changed wherever the calendar can be written,
whoever organised it; an invitation still shows whether you said yes, maybe
or no.

Where invitations reach such a server from elsewhere (a read-only mirror of
a work calendar, or an imported history), Datebook still reads whether you
said yes, so they can be marked (below), if it knows the addresses they were
sent to. List them under the account in `accounts.json`:
`"addresses": ["me@work.example", "old@example.com"]`.

An edit changes only what you changed: the event is read from the server,
just those lines are rewritten, and everything else in it (alarms, time
zones, notes other apps keep there) goes back exactly as it was.

### Registering the apps

Google and Microsoft only let an app read your calendar if it's registered
with them, so you register your own. Nobody else's app ever sees your data.

**Google** (once): in the Google Cloud Console, make a project, enable the
**Google Calendar API**, and set up the OAuth consent screen with the scope
`https://www.googleapis.com/auth/calendar`. Set its publishing status to
**In production** (Testing mode signs you out every 7 days; you don't need
Google's verification for your own use). Then Credentials → Create OAuth
client ID → **Desktop app**, and download the JSON.

**Microsoft** (once per organisation you sign in to): in the Entra admin
centre, Entra ID → App registrations → New registration (single tenant). Under
Authentication, turn on **Allow public client flows**. Under API permissions
add Microsoft Graph, delegated: `Calendars.ReadWrite`, `User.Read` and
`offline_access`. Note the application (client) ID and the directory (tenant)
ID. If the organisation requires admin consent, an admin has to grant it once.

## Using it

- **Click an event** to open it: edit it, delete it, answer it, open it in
  Google Calendar or Outlook, or join it. **New** (or `n`) starts one on the
  selected day.
- **Drag out a new event** in a day, week, work week or days view, as in
  Google Calendar: press on an empty slot for the start, drag down (or up)
  for the length, in 15-minute steps, and let go to fill in the rest. A
  click starts one of the usual length there; Escape while dragging drops
  it. Your own events still drag to a new time.
- **Guests:** an event lists everyone invited and their answers. On one you
  can edit, **−** takes a guest off and the box below adds a name or an
  address (several, separated by commas, or press Enter after each). Names
  come from people already on your events. Nothing is sent until **Save**.
  From a terminal: `calendar-ctl guests <uid>`, and `calendar-ctl update <uid>
  --invite <email> --uninvite <email>`.
- **Your meeting rooms.** Put them in
  `~/.config/blacksheep.calendar/meeting-links.txt`, one a line: a name,
  then the https link. Blank lines and lines starting with `#` are skipped.

  ```
  Work room  https://teams.microsoft.com/l/meetup-join/…
  Mine       https://us02web.zoom.us/my/you
  ```

  While that file has a room in it, Location lists the names, and choosing
  one fills in the link. Teams, Zoom, Meet, Webex and Proton Meet links
  still get a Join button after the event is saved. With no file, the form
  is unchanged. The file stays on this machine; saving an event sends only
  the link you chose, as its location.
- **Calendars:** click one in the list on the left to show or hide it. A
  hidden calendar isn't downloaded at all. `calendar-ctl choose` does the
  same in a checklist.
- **Settings** (the gear, or `,`): the calendar new events start on, and
  how long they run (15 minutes to 2 hours, an hour by default). Each event
  can still be put on another calendar or made longer in its own form.
- **Keys:** `1`–`6` views, `[` `]` or the arrow keys to step, `t` today,
  `n` new event, `,` settings, `w` to flip the first day of the week.
- **Sync** runs every three minutes while the shell runs, and when you open
  the calendar. `calendar-ctl sync` runs one by hand.

**Settings** (in the widget's entry in `shell.json`, all optional):
`"layout": "classic"` starts in compact mode; `"reminders": false` turns
reminders off; `"view"` is the view it opens in; `"daysCount"` is how many
days the days view shows (2 to 7, 4 by default); `"defaultCalendar"`
(`"<account>/<calendar id>"`) and `"defaultDuration"` (15, 30, 45, 60, 90 or
120 minutes) are what the Settings sheet writes; `"format"` is the clock's
own format, and its 12- or 24-hour choice carries into the calendar.
`"eventMarks": false` (also in Settings) turns off the marks on events:
an invitation waiting for your answer is outlined, one you said maybe to
is striped, and free time is faded.
`"dayStart"` and `"dayEnd"` (whole hours, 7 and 21 by default) are the
working hours: the day, week and days views fit them to their height, the
rest of the day is there by scrolling, and the hours outside them are
shaded unless `"showWorkingHours": false`. The Settings sheet sets all
three.

**Key bindings:** the calendar answers IPC, so you can bind keys to it, e.g.

```bash
qs ipc -p /usr/share/omarchy/shell call blacksheep.calendar newEvent
qs ipc -p /usr/share/omarchy/shell call blacksheep.calendar view week   # day, week, workweek, month, year
qs ipc -p /usr/share/omarchy/shell call blacksheep.calendar toggle      # also compact, expand
```

## Remove

Sign out of each account first, while the tool is still there. That deletes
its tokens from the keyring:

```bash
C=~/.config/omarchy/plugins/blacksheep.calendar/scripts/calendar-ctl
$C list                 # the account names
$C remove Personal      # and so on, for each one
omarchy plugin remove blacksheep.calendar
omarchy plugin enable omarchy.clock --section center
```

What's left afterwards is the non-secret account list in
`~/.config/blacksheep.calendar/`, and the event copy in
`~/.cache/blacksheep.calendar/`. Both are safe to delete. To revoke access on
the providers' side as well, remove the app at
myaccount.google.com/permissions, delete the app registration in Entra, and
revoke the app password in Fastmail's settings.

## Requirements

Omarchy (it's built on the shell's own clock and notifications), `python3`,
and `secret-tool` with a running keyring (Omarchy has both). `gum`, which
Omarchy ships, is used only by `calendar-ctl choose`. No sudo, no system
files, and no services: sync and reminders run inside the shell.

## How it works

`scripts/omcal/` does the talking. Google is fetched per calendar with
`singleEvents` and kept current with `updatedMin`; Microsoft uses Graph's
`calendarView/delta`; CalDAV asks the server to expand each calendar's
series in the window (or, for a calendar the server can't expand, reads it
as stored and expands it here), and fetches a calendar again only when its
ctag has changed. A calendar that can't be read keeps its last copy and is
named in red, and the account's other calendars still sync. A CalDAV change reads the event's `.ics` file, patches only the
lines being changed, and puts it back guarded by its ETag. A copy of the next four months (and the last five weeks)
lives in `~/.cache/blacksheep.calendar/`, and the widget reads one file from
it. Every change you make is written straight to the provider, guarded by the
event's etag, then applied to the local copy at once, before the next sync
confirms it. Times are kept in UTC, and only turned into local time on screen.

`tests/run.sh` runs the tests: the widget's date, editing, reminder and
"next up" logic under node, and the sync's link-finding, time parsing,
de-duplication, iCalendar reading and writing, and CalDAV sync and editing
(against a fake server) under Python.

## License

MIT — see [LICENSE](LICENSE). Parts of the panel are derived from Omarchy's
own clock (MIT).
