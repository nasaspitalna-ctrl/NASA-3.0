# NASA Steam Helper — Firefox MVP

A local-first Firefox WebExtension that authenticates with Steam OpenID, saves the signed-in user's SteamID64 and profile URL, and provides a redacted storage-key audit.

## Privacy and scope
- Sign-in is performed on the real `steamcommunity.com` site.
- The extension never requests, reads, or stores a Steam password, session cookie, or Steam Guard code.
- The companion verifies the OpenID assertion with Steam.
- Saved account data stays in this Firefox profile until exported or disconnected.
- The audit checks only names of keys in the active Steam page's localStorage and sessionStorage.
- The audit never reads, returns, logs, or exports stored values or cookie contents. HttpOnly cookies are not accessible to page JavaScript.
- No analytics, remote database, Telegram integration, or third-party data transfer.

## Run locally (Windows 11 / PowerShell)
From the repository root:

```powershell
py -3 .\extensions\steam-helper\steam_auth_server.py
```

Keep that terminal open. In Firefox, open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on…**, and select `extensions/steam-helper/manifest.json`.

Open a Steam Community or Steam Store tab, refresh it after loading the extension, then open the popup and click **Scan current Steam tab**. The report gives only counts and broad categories; it does not reveal key names or values.

For account backup, click **Connect Steam account**, complete login on Steam, then use **Export JSON**.

## Tests
```powershell
py -3 -m unittest discover -s extensions\steam-helper\tests -v
```

## Limitations
The storage audit is a heuristic, not proof of compromise or safety. It cannot inspect HttpOnly cookies, browser-internal stores, other origins, or server-side sessions. A matching key name may be a false positive; no match does not prove that no credentials exist. Revoke suspicious sessions using Steam's official account-security controls.
