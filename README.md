<p align="center"><img src="web/static/icon.svg" width="96" alt=""></p>
<h1 align="center">immissing</h1>
<p align="center">Know when a phone stops backing up to <a href="https://immich.app">Immich</a>.<br><sub>A community project, not affiliated with Immich.</sub></p>
<p align="center">
<a href="https://github.com/HomeLabineer/immissing/releases/latest"><img src="docs/images/badges/version.svg" alt="Latest version"></a>
<a href="LICENSE"><img src="docs/images/badges/license.svg" alt="License: AGPL 3.0 or later"></a>
<a href="#good-to-know"><img src="docs/images/badges/immich.svg" alt="Works with Immich v3 and v4"></a>
<a href="https://github.com/HomeLabineer/immissing/actions/workflows/image.yml"><img src="https://github.com/HomeLabineer/immissing/actions/workflows/image.yml/badge.svg?branch=main" alt="Tests and image build"></a>
<a href="https://ko-fi.com/homelabineer"><img src="docs/images/badges/ko-fi.svg" alt="Leave a tip on Ko-fi"></a>
</p>
<p align="center"><a href="#install">Install</a> · <a href="docs/phone-help.md">Phone help</a> · <a href="../../issues">Report a problem</a></p>

![The list of users: two are missing, one has no phone signed in, one is getting quiet, and the rest are backing up](docs/images/users.webp)

You set up Immich for your family. Then someone gets a new phone, or the app signs them out, and backup quietly stops. Nobody notices until the photos are gone.

immissing is a small container that runs next to Immich and watches for that. When someone has had no new upload for a few days, it tells them, you, or both.

> **Beta.** It has only run on one server so far, with email and ntfy. [Tell us how it goes on yours.](../../issues)

## What it does

- **Keeps a clock per person,** from their last upload. You choose how many days of silence is too long, for everyone or per person.
- **Tells you why.** No phone signed in, the app gone silent, or the app in contact but not uploading: each gets its own advice.
- **Messages people gently:** an alert, a few reminders, a note when their phone is back, and an all clear when photos arrive. With quiet hours, snooze, and wording you can change.
- **Never surprises anyone.** Everyone starts unwatched, and alerts come to you until you've checked that a channel reaches them.
- **Sums up the week,** if you want: one message on who is backing up and who isn't, even when all is well.
- **Sends by** email, ntfy, Gotify, Pushover, Telegram, Discord, Slack, Matrix, a webhook, or any [Apprise](https://github.com/caronc/apprise) address.
- **Only reads from Immich.** Its key can't open photos or change anything.

Click a picture to see it larger.

<table>
<tr>
<td align="center" width="33%"><a href="docs/images/person.webp"><img src="docs/images/person.webp" alt="One person's page, with the last upload, snooze buttons and the messages sent"></a><br>What's going on with one person</td>
<td align="center" width="33%"><a href="docs/images/messages.webp"><img src="docs/images/messages.webp" alt="The message editor with a filled-in preview beside it"></a><br>Your own wording, with a preview</td>
<td align="center" width="33%"><a href="docs/images/rules.webp"><img src="docs/images/rules.webp" alt="Alert rules: when to alert, how often to repeat, and quiet hours"></a><br>When to alert, and how often</td>
</tr>
<tr>
<td align="center" width="33%"><a href="docs/images/history.webp"><img src="docs/images/history.webp" alt="The history of every message, who it went to and whether it was sent"></a><br>Every message, and if it was sent</td>
<td align="center" width="33%"><a href="docs/images/devices.webp"><img src="docs/images/devices.webp" alt="A list of phones with when each was last in contact"></a><br>When each phone was last seen</td>
<td align="center" width="33%"><a href="docs/images/dark.webp"><img src="docs/images/dark.webp" alt="The list of users in the dark theme"></a><br>Dark theme</td>
</tr>
</table>

## Install

You need Docker, and an Immich server on v3 or v4 where you're the admin.

1. Save this as `compose.yaml` in a new folder:

   ```yaml
   services:
     immissing:
       image: ghcr.io/homelabineer/immissing:latest
       container_name: immissing
       ports:
         - "8090:8090"
       volumes:
         - ./data:/data
       environment:
         TZ: Etc/UTC # your time zone
       restart: unless-stopped
   ```

2. Make the data folder and start it. The container runs as user 1000, which has to be able to write there:

   ```bash
   mkdir -p data && sudo chown 1000:1000 data && docker compose up -d
   ```

3. Get the one-time setup code from the log:

   ```bash
   docker logs immissing
   ```

4. Open `http://your-server:8090`, enter the code, and create your login.
5. In Immich, make an API key on your admin account with only these five permissions, and paste it in:

   `adminUser.read` · `server.statistics` · `library.read` · `library.statistics` · `adminSession.read`

6. Add a channel, send yourself a test, and switch on the people you want to watch.

To message someone directly, open their page, switch a channel on, send them a test, and click **They got it** once it arrives.

**To update:** `docker compose pull && docker compose up -d`. What's new is in the [changelog](CHANGELOG.md).

## Good to know

- **It sees uploads, not photos.** Someone who hasn't taken any pictures looks the same as someone whose backup stopped. That's why the messages are gentle, and why you can snooze.
- **Keep the panel off the open internet.** It holds a key that can list your Immich users.
- **Forgot the password?** `docker exec -it immissing immissing reset-password`
- **Keys and passwords are stored in `data`,** readable only by the container's user, and not encrypted. To keep the Immich key out of there, give it as a Docker secret with `IMMICH_API_KEY_FILE`.
- **To lock the Immich address,** set `IMMICH_URL` on the container. The panel then can't change it. Either way, the saved key is only ever sent to the saved address.
- **Phone tips:** messages link to Immich's own page about phone backup. [docs/phone-help.md](docs/phone-help.md) is a shorter one you can use or copy; set the address under Messages.
- **New Immich versions:** a weekly check compares the newest release with everything immissing reads.

## Privacy

Everything stays with you. immissing talks to your Immich server and to the channels you add, and to nothing else unless you ask it to. No data is collected: there are no statistics and no account.

Two things can reach out, both your choice:

- **Checking for updates** asks GitHub for the latest version number. It happens when you click *Check now*, or once a day if you turn that on in Settings. It's off by default, and sends nothing about you, your server or the people on it. As with any website, GitHub sees the internet address the request comes from.
- **Reporting a problem** opens GitHub in your browser. You post the report yourself, after reading it. It leaves out names, addresses and keys.

A message goes through the service you picked for it, such as your mail provider or Discord.

## Help

- **Something's wrong?** In immissing, open Settings > About, click *Make a diagnostics report*, and [open an issue](../../issues). The report leaves out names, addresses and keys. If the panel won't open: `docker exec immissing immissing diagnostics`
- **A security problem?** Please report it in private, see [SECURITY.md](SECURITY.md).
- **Support the project:** [leave a tip on Ko-fi](https://ko-fi.com/homelabineer). immissing is free either way.
- **Want to help?** Bug reports and ideas are welcome. For code, see [CONTRIBUTING.md](CONTRIBUTING.md) first.

## Built with AI

AI wrote nearly all of immissing's code and text, directed by HomeLabineer and tested on a real Immich server. It was written by Claude Opus 5.5 and 5.6 in Claude Code.

## License and credits

Copyright © 2026 HomeLabineer and contributors.

immissing is free software under the [GNU Affero General Public License](LICENSE), version 3 or any later version. You may use, change and share it. If you pass on a changed version, or let others use one over a network, share its source under the same terms. It comes without any warranty.

The panel is built with Immich's own component library, [`@immich/ui`](https://www.npmjs.com/package/@immich/ui). See [THIRD_PARTY.md](THIRD_PARTY.md) for everything immissing is built with.

immissing is not affiliated with or endorsed by Immich.
