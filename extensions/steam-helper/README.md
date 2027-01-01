# NASA Steam Helper — Firefox MVP

A local-first Firefox WebExtension that authenticates with Steam OpenID and saves the signed-in user's SteamID64 and profile URL in Firefox extension storage.

## Privacy and scope
- Sign-in is performed on the real `steamcommunity.com` site.
- The extension never requests, reads, or stores a Steam password, session cookie, or Steam Guard code.
- The companion verifies the OpenID assertion with Steam.
- Saved account data stays in this Firefox profile until exported or disconnected.
- No analytics, remote database, Telegram integration, or third-party data transfer.

## Run locally (Windows 11 / PowerShell)
From the repository root:

```powershell
py -3 .\extensions\steam-helper\steam_auth_server.py
```

Keep that terminal open. In Firefox, open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on…**, and select:

`extensions/steam-helper/manifest.json`

Open the extension popup and click **Connect Steam account**. Complete the login on Steam. Return to the popup; the SteamID64 and profile URL should appear. Use **Export JSON** to create a local backup.

## Tests
Run:

```powershell
py -3 -m unittest discover -s extensions\steam-helper\tests -v
```

## Limitations
This MVP saves the authenticated account identifier and profile URL only. It does not collect email addresses, passwords, inventory, friends, or private account data. Steam profile details beyond the identifier require separate, explicit feature work and appropriate official APIs.
