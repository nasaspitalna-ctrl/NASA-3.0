# NASA Steam Helper — Firefox extension

A local-first Firefox WebExtension with two independent modules:

1. **Steam Account Backup** — Steam OpenID sign-in, local SteamID64/profile reference, backup snapshots, JSON export/import.
2. **Authentication Security Auditor** — redacted inspection of storage key names on the active Steam Community/Store page, count-change comparison, and JSON report export.

## Privacy and security
- Sign-in happens on the real Steam OpenID page; the companion verifies Steam's assertion.
- The extension does not request, read, store, export, or transmit passwords, Steam Guard codes, session cookies, authentication tokens, or storage values.
- The auditor examines only localStorage/sessionStorage key names and returns broad categories/counts. It never returns raw key names or values.
- Account backup contains only SteamID64, profile URL, timestamps, and backup metadata.
- Data is stored in this Firefox profile. Exported JSON files are under the user's control.
- The local companion binds only to 127.0.0.1:8767. No analytics, Telegram integration, remote database, or third-party transfer.

## Run on Windows 11
From the repository root, start the companion in PowerShell:

```powershell
py -3 .\extensions\steam-helper\steam_auth_server.py
```

Keep it running. In Firefox open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on…**, and select `extensions/steam-helper/manifest.json`.

Open a Steam Community or Steam Store page and refresh it after loading the extension.

## Account backup
1. Open the extension popup and select **Connect Steam account**.
2. Complete authentication on Steam.
3. Select **Create backup** to create a local snapshot.
4. Use **Export JSON** to save an account backup file.
5. **Import backup** validates a previously exported schema-1 file and restores the account reference locally.
6. **Disconnect** clears local account and backup snapshots.

This is an account-identity backup, not a backup of games, purchases, wallet balance, inventory, credentials, or account recovery secrets.

## Security audit
1. Open a Steam Community or Store tab and refresh it if it was already open.
2. Open the extension popup and click **Scan current Steam tab**.
3. Review broad category counts and whether those counts changed since the previous scan.
4. Use **Export audit report** to save a redacted JSON report.

## Tests
```powershell
py -3 -m unittest discover -s extensions\steam-helper\tests -v
```

## Limitations
The audit is heuristic. It cannot inspect HttpOnly cookies, browser-internal stores, other origins, or server-side sessions. A matching key-name pattern may be a false positive; no match does not prove that no credentials exist. Count changes are indicators, not proof of compromise. Use Steam's official account-security controls to review or revoke sessions if concerned.
