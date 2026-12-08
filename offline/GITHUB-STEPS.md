# Build offline-final-v1.0.30 (Round 31): what to do now

This installer is built from **today's code**, so the offline app gets every online feature that works without internet. Existing installations keep their data, licence key, remaining trial days and start-up password; install the new version over the old one.

1. In Emergent, click **Save to GitHub** (top right) and save to your repository (`skch8233/EasyBooks`).
2. Open `https://github.com/skch8233/EasyBooks/actions`, click **Build Windows installer** on the left, then **Run workflow** -> branch **main** -> **Run workflow**. (A plain Save to GitHub does not build, because an offline release already exists; the manual run always builds.)
3. Wait 20-30 minutes for the **green tick**. A red cross: open it, click **Re-run all jobs**; if it fails again send a screenshot of the red step.
4. Open **Releases**: the newest release **offline-final-v1.0.30** (if that tag already exists, the same name plus a date-time stamp) is marked **Latest** and has **EasyBooksSetup.exe** under Assets.
5. The Download page on hannusoft.com already points at `releases/latest/download/EasyBooksSetup.exe`, so it serves the new installer straight away. Nothing changes on the website.
6. On a PC with the old version: download, double-click EasyBooksSetup.exe, install over it, open EASYTALLY BOOKS. Enter the start-up password if you set one. Your books, CA clients and licence are all still there.

The version number comes from `offline/VERSION.txt` (now `1.0.30`). For a later offline release, change that line (e.g. `1.0.31`) before Save to GitHub and run the workflow again.

---

# Get your Windows installer from GitHub: simple steps

You don't need a Windows PC or any software. GitHub builds the installer for you, for free.

## One time: save the code to GitHub
1. In Emergent, click **Save to GitHub** (top right). Pick your GitHub account and create or choose a repository, for example `easybooks`. Click **Save**.
2. That's it. Every time you click **Save to GitHub** again, a new installer is built automatically.

## Watch the build (about 15–25 minutes)
1. Open **github.com**, then your repository.
2. Click the **Actions** tab at the top. You will see **Build Windows installer** with a yellow dot (working).
3. When the dot turns into a **green tick**, the installer is ready. A **red cross** means it failed: click it, then **Re-run all jobs**. If it still fails, send a screenshot of the red step to support.
4. If you see a button saying "I understand my workflows, go ahead and enable them", click it first.

## Find the installer
1. In your repository, click **Releases** on the right side (or open `https://github.com/YOUR-USER/YOUR-REPO/releases`).
2. The newest release, marked **Latest**, has **EasyBooksSetup.exe** under **Assets**.
3. This link always gives the newest installer. Replace the names with yours:
   `https://github.com/YOUR-USER/YOUR-REPO/releases/latest/download/EasyBooksSetup.exe`

## Put it on your Download page
1. Sign in to EASYTALLY BOOKS as the platform admin, then open **Platform**, then **Offline licences**.
2. Under **Offline .exe download link**, type your GitHub `user/repo` (for example `ravi/easybooks`) and click **Use latest GitHub release**. Then click **Save**.
3. The `/download` page now has a one-click **Download for Windows** button. You never need to change it again: it always gives the newest build.

**Important:** the repository must be **Public**, or customers can't download the file. To change it: Settings → General → Danger Zone → Change visibility. Your licence signing key is NOT in the code, so making the repository public is safe.

## What customers see
1. Click **Download for Windows** and open **EasyBooksSetup.exe**.
2. Windows may show "Windows protected your PC" because the installer isn't digitally signed yet. Click **More info**, then **Run anyway**.
3. The installer asks no questions. It installs, adds a **desktop shortcut** and opens EASYTALLY BOOKS automatically.

## Changing your website address later (one place)
When you have a website, open `offline/build-settings.txt` and change this line:
```
WEBSITE_URL=https://YOUR-EASYBOOKS-SITE
```
to your address, for example `WEBSITE_URL=https://books.hannusoft.com`. Then click **Save to GitHub**. The next installer has "Activate online" switched on. Until then, customers activate with the paste-code option.


## Final offline version (frozen)
The offline Windows version is frozen at the build that includes CA multi-client access.
- The next **Save to GitHub** builds that installer and publishes it as a release tagged `offline-final-v1.0.N`, marked latest. The Download page link (`releases/latest/download/EasyBooksSetup.exe`) then serves it.
- Every later push sees that a published `offline-final*` release with EasyBooksSetup.exe exists and skips the whole build. The installer never changes again.
- If the website address must go into the installer, set `WEBSITE_URL` in `offline/build-settings.txt` before that final Save to GitHub.
- To rebuild on purpose: run the workflow manually (Actions > Run workflow). Tags are never deleted or reused.

## Rebuilding the frozen offline installer with a fix
1. On GitHub open Actions > "Build Windows installer" > **Run workflow** (branch main). A manual run always builds.
2. It publishes a NEW release with a new tag `offline-final-v1.0.N` (run number), attaches EasyBooksSetup.exe and marks it latest. Old releases and tags are kept; tag names are never deleted or reused (the repository may use immutable releases).
3. The Download link (`releases/latest/download/EasyBooksSetup.exe`) then serves the new installer. Later pushes skip the build again (frozen).
