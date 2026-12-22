# Saving birth details to your Google Sheet

The app can send a person's name, date, time and town of birth to one Google Sheet that you own,
but only when they tick "Save these birth details to Astro's records" on the birth details
screen. The box starts unticked, and the app works the same without it. Every phone also keeps
its own list of people it has used, so they can be picked again.

The sheet is reached through a small Google Apps Script web app that can only **add** rows. It
has no way to read rows back, so its address being inside the app reveals nothing that is
already in the sheet. No Google keys or passwords are in the app or in this repository.

## Your part (about 5 minutes, once)

1. In Google Drive, create a new Google Sheet, for example "Astro profiles".
2. In the sheet, open **Extensions → Apps Script**. Delete what is there and paste the whole of
   [`sheet_script.gs`](sheet_script.gs). Save.
3. Click **Deploy → New deployment**. Under "Select type" choose **Web app**.
   - Description: Astro
   - Execute as: **Me**
   - Who has access: **Anyone**
   Click **Deploy**, then **Authorize access** and allow it with your Google account
   (Google shows a warning because the script is yours and unverified; choose Advanced → Go to
   the project).
4. Copy the **Web app URL**. It looks like `https://script.google.com/macros/s/…/exec`.
5. On GitHub, open the repository's **Settings → Secrets and variables → Actions → New repository
   secret**. Name: `ASTRO_SHEET_URL`. Value: the URL from step 4. Save.
6. Start a new build: **Actions → Android APK → Run workflow**, or push any change. The next
   release at the usual download link shows the tick box.

A "Profiles" tab with headings is created on the first saved person.

## If you change the script later

Use **Deploy → Manage deployments → Edit (pencil) → Version: New version → Deploy**. That keeps
the same URL, so the secret does not need to change. A brand new deployment gives a new URL,
which would need the secret updated and a new build.

## Turning it off

Delete the `ASTRO_SHEET_URL` secret and rebuild: the tick box disappears. To stop the current
app version from adding rows, open the script and **Deploy → Manage deployments → Archive**.
