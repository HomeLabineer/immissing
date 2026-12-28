# Changelog

Every version lists what was **added**, **changed**, **fixed** or **removed**, and anything about **security**.

Version numbers: `0.x` while immissing is in beta. The middle number goes up for a release with
new features, the last one for fixes only.

## 0.11.0 (2026-12-28)

### Added

- A weekly summary for the admin, under Admin alerts. Off until you turn it on. It comes even when all is well, so a missing one tells you to check that immissing is running

### Changed

- The menu has two groups: Users, Devices and History, then everything you set up once
- "Who people ask for help" and the phone tips page moved from Settings to Messages
- "No photos after" in Alert rules is now "Follow up after reconnecting"

### Fixed

- The time zone looked empty in Settings when it was `Etc/UTC`, as in the example compose file
- On a phone, the last message types under Messages were cut off
- Messages showed an error page until Immich was connected
- A message that failed is no longer retried to an address or channel you've since changed or switched off
- Message previews show dates in the server's time zone, as the messages do

### Security

- `IMMICH_URL` locks the Immich address: Settings shows it, and the panel can't change it or test another one
- The saved API key is only ever sent to the saved address. To use another address, paste the key again. If the address redirects to another server, immissing stops and says so. Enter the final address instead. With a key from a Docker secret, change the address with `IMMICH_URL`

## 0.10.0 (2026-12-28)

### Added

- Check for a new version in Settings > Updates, by hand or once a day. The daily check is off until you turn it on, and sends you one message per version. It only asks GitHub for the latest version number, sends nothing about you or your server, and never installs anything

## 0.9.0 (2026-12-27)

### Added

- Diagnostics report for GitHub issues, in Settings > About or with `immissing diagnostics`: versions, rules, channels, each person's timing and recent errors. Names, addresses and keys are left out
- A license: AGPL 3.0 or later. Before this, all rights were reserved

### Changed

- The "connected" and "no photos yet" messages, and the phone help page, now point to the app's main Enable Backup switch first. It's easy to miss after setting everything else
- Release images are tagged `latest` again, next to their version
- The image is built with exact dependency versions, listed in `server/requirements.txt`

## 0.8.1 (2026-12-22)

### Fixed

- "Backing up" now needs an upload immissing has actually seen. Someone with none yet shows "No upload yet", or "Not backing up" when no phone of theirs is signed in
- Someone sent an alert by hand shows as Missing until an upload arrives, and their page says when the reminder goes out instead of promising a first alert

## 0.8.0 (2026-12-22)

### Added

- Two new messages for when a phone is in contact again after an alert, or newly signed in. The first goes out after half an hour: connected, waiting for the first upload. If a photo arrives before that, only the all clear is sent. The second follows if nothing arrives within 2 days (Alert rules → No photos after): backup may be off or waiting for Wi-Fi or a charger. Reminders wait in the meantime. Both can be reworded on the Messages page

### Changed

- The all clear now says they're connected and at least one new photo has been backed up

### Fixed

- Messages keep counting the days from the start of the silence after a phone comes back. They used to jump to the day watching began

## 0.7.0 (2026-12-22)

### Added

- History shows what each message said, as it was sent. When the person and the admin got different texts, both are there. Earlier messages show up too, except the very first alpha ones

## 0.6.1 (2026-12-21)

### Added

- Tested against Immich v4.0.1: connecting with the five-permission key, counts (external library photos left out), phones and browsers, uploads and deletions all work

### Changed

- A key missing a permission now names it, for example `adminSession.read`, instead of an address

### Removed

- Images are no longer also tagged `latest`

## 0.6.0 (2026-12-21)

### Added

- "Send alert now" on a person's page
- People with no phone signed in are flagged, and their messages include setup steps
- Messages say who to ask for help: Immich's admin account, or a name and email set in Settings. New placeholders: `{email}`, `{phone_note}`, `{admin_name}`, `{admin_email}`, `{admin_contact}`

### Changed

- Watching someone only tracks them: their alerts go to the admin until a channel of their own is switched on and verified (send a test, then "They got it"). Replaces the "Send messages to people" switch and the "Tell the user" rule. The Users list shows who only reaches the admin
- The upload clock counts from a person's last device contact when that is earlier than the day watching began, so someone silent for weeks is flagged at once
- The name is written in lowercase: immissing

## 0.5.0 (2026-12-20)

### Added

- Every channel sends: ntfy, Gotify, Pushover, Telegram, Discord, Slack, Matrix and any Apprise address, plus webhooks with JSON
- Failed sends are retried after 15 minutes, 1 hour and 4 hours
- Rules and Messages save as you go; History shows one row per decision with a person filter; "Send test to me" on Messages; phone help page and `{help_url}`

## 0.4.0 (2026-12-20)

### Added

- Email over SMTP, with test buttons and a delivery history

## 0.3.0 (2026-12-20)

### Added

- One container: login with a one-time setup code, first-run setup, settings, and the panel talking to the server

## 0.2.0 (2026-12-20)

### Added

- The core: reads Immich v3 and v4, keeps an upload clock per person, decides alerts, reminders and all clears

## 0.1.0 (2026-12-20)

### Added

- The admin panel's screens, on made-up data
