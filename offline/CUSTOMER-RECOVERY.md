# Offline app says "server did not start" after updating to 1.0.30

## Why it happened
The 1.0.30 installer was rebuilt from newer code. That code added the official ITR and e-way bill JSON checks, which need the Python library `jsonschema`. The library was missing from the offline bundle, so the local server stopped before it could open. The customer's books were never touched.

## Fix (version 1.0.31)
- `jsonschema` is now in the offline bundle, and the e-way bill schema file ships with it.
- Feature modules load one at a time. If one ever fails, the app still opens without that feature.
- Online-only parts (Voice Accounting, Play Store, UPI/NEFT payment verification) are not loaded offline.
- Every start writes logs to the `logs` folder inside the data folder. The error message shows the paths and has an "Open log folder" button.
- A leftover server from the old version is stopped before the new one starts. A database that is still running is reused.
- The GitHub build now starts the server as a self-test, so a broken installer can never be published again.

## Customer's PC: step by step
1. Close EASYTALLY BOOKS. If it is still listed in Task Manager, end `EasyBooks`, `easybooks-server.exe` and `mongod.exe`.
2. Back up the books. Press Windows + R, type `%APPDATA%\Easy Books` and press Enter. Copy the whole `data` folder to a USB drive or another folder (for example `D:\EasyBooks-backup-<date>`). Everything is in this folder: books, licence and settings.
3. If you need the error log, it is at `%APPDATA%\Easy Books\data\logs\` (`server.log`, `server-startup.log`, `database.log`).
4. Download the new installer (1.0.31) from hannusoft.com/download, or from GitHub Releases (latest `offline-final-v1.0.31`).
5. Run it over the existing install. Do NOT uninstall first, and do NOT delete the data folder.
6. Open EASYTALLY BOOKS. The same books, licence and start-up password appear.
7. If it still does not open, click "Open log folder" in the error message and send `server.log` and `server-startup.log` to support@hannusoft.com.
