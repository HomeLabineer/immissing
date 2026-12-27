# Security

## Report a problem

Write to **hello@homelabineer.com**, not a public issue. Say what you found and how to repeat it. Please don't send real API keys or people's data.

This is a small project, so replies can take a few days. You'll hear when a fix is out, and you're credited in the changelog if you want to be.

## Which versions get fixes

The latest release. Fixes are not made for older ones, so update first.

## What immissing holds

- An Immich API key with five read permissions. It can list your Immich users with their email addresses, photo counts and signed-in devices. It can't open photos or change anything.
- The passwords, tokens and addresses of the channels you add.
- People's names, email addresses, last upload times and devices, and the messages sent to them.

All of it is in `/data`, readable only by the container's user and not encrypted. Protect that folder and its backups. The panel never sends a saved secret back to the browser.

Keep the panel off the open internet, and put it behind HTTPS if you reach it from outside your home.
