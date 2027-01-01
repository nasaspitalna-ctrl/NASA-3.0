# Steam Helper

A Manifest V3 Chrome/Edge extension starter inside the NASA-3.0 repository.

## Current features

- Save a Steam Community profile URL locally.
- Export extension data to JSON.
- Import a validated JSON backup.
- Clear saved extension data.
- Uses `chrome.storage.local`; no remote storage service is contacted.

## Install locally

1. Open `chrome://extensions` in Chrome or `edge://extensions` in Edge.
2. Enable **Developer mode**.
3. Choose **Load unpacked**.
4. Select this `extensions/steam-helper` directory.

## Security and authentication status

This starter does **not** implement Steam account authentication. A saved profile URL is not proof of account ownership. The extension does not request, read, or store Steam passwords, browser cookies, or session tokens.

A future sign-in feature should use Steam OpenID through a small trusted relying-party backend that validates the OpenID response server-side. Do not collect Steam credentials inside the extension.

## Permissions

- `storage`: save the profile URL and backup data locally.
- `https://steamcommunity.com/*`: reserved for future profile-related integration; no page content is currently read.
