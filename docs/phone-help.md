# Is my phone backing up to Immich?

A short check for iPhone and Android. Immich's own guide has more detail: [Mobile backup](https://docs.immich.app/features/mobile-backup) and its [FAQ](https://docs.immich.app/FAQ).

## New phone, or nothing signed in?

1. Install the Immich app from the App Store or Google Play.
2. Enter your server address. It's in the message you got, or ask whoever runs your Immich.
3. Sign in with the email address your Immich account uses.
4. Forgot your password? Immich has no reset link. Ask whoever runs your Immich: they can give you a temporary one, and you choose a new one when you sign in.
5. Turn on backup, as below.

## Both phones

1. Open the Immich app and sign in.
2. Tap the cloud icon at the top right. That's the backup screen.
3. Make sure **Enable Backup** is on. It's easy to miss, and the other backup settings (albums, mobile data, charging) do nothing until it is.
4. Check that the number of photos still to back up goes down.
5. Open the app now and then. Phones run background backup less often for apps you never open.

### Back up your camera, not everything

Choose only the albums with your own photos and videos, usually **Camera** (or **Recents** on iPhone). Leave out:

- WhatsApp, Messenger and other chat apps, which save every photo people send you
- Downloads, Screenshots, and folders of saved GIFs and memes

You pick albums on the backup screen. To leave one out, double-tap it so it shows as excluded.

## iPhone

1. Open **Settings > General > Background App Refresh**, and make sure it's on, and on for Immich.
2. Low Power Mode pauses background backup. Turn it off when you don't need it.
3. iPhones decide when apps run in the background. Opening Immich now and then makes backups happen more often.
4. If you use **Recents**, it holds everything on the phone. To skip a chat app's photos, exclude its album too.

## Android

1. Allow background backup in the Immich app's backup settings.
2. Stop the phone from putting Immich to sleep: **Settings > Apps > Immich > Battery**, and choose **Unrestricted** (the words differ between phone makers).
3. Some phones are strict about apps running in the background. [Don't kill my app](https://dontkillmyapp.com/) has the steps for each brand.
4. If backup only runs on Wi-Fi or while charging, check those switches in the backup settings. Allowing mobile data means photos get backed up when you're away from home too.

## Still stuck?

Ask whoever runs your Immich server. They can see when your phone last connected and whether new photos are arriving.
