# SmartDMS Windows Office Bridge

This optional Windows companion lets the SmartDMS website hand an authenticated document to the user's desktop office application.

## Supported file types

- Word: `.doc`, `.docx`
- Excel: `.xls`, `.xlsx`
- PowerPoint: `.ppt`, `.pptx`

## Application selection

1. Microsoft Office is tried first through its Windows COM automation interfaces.
2. If Microsoft Office is unavailable, LibreOffice is tried.
3. ONLYOFFICE Desktop Editors and WPS Office are checked next.
4. Finally, Windows' registered file association is used, allowing another installed compatible office application to open the file.

For Microsoft Office, the bridge remembers the last active Word page, Excel worksheet and cell, or PowerPoint slide for each document on that Windows profile. The remembered position is restored the next time that document is opened through SmartDMS. LibreOffice and other fallback applications are launched normally; automatic position tracking is currently specific to Microsoft Office COM automation.

## Build

The GitHub Actions workflow `.github/workflows/office-bridge.yml` builds a Windows executable and publishes it as a workflow artifact named `SmartDMSOfficeBridge-win-x64`.

Download the artifact from a successful workflow run and extract `SmartDMSOfficeBridge.exe`.

## Install on each Windows client

1. Download `install.ps1` from this folder.
2. Put `SmartDMSOfficeBridge.exe` in the same folder.
3. Open PowerShell in that folder.
4. Run (replace the URL with the SmartDMS backend URL reachable from this PC):

   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   .\install.ps1 -ApiBaseUrl "https://smartdms.your-domain.example"
   ```

The installer registers the `smartdms://` protocol for the current Windows user and stores the API URL under `%LOCALAPPDATA%\SmartDMSOfficeBridge\config.json`. No administrator rights are required.

## Security and behaviour

- The browser requests a signed, 90-second handoff ticket from the authenticated SmartDMS API.
- The bridge redeems that ticket over HTTP(S); the user's long-lived bearer token is never placed in the protocol URL or process arguments.
- The backend rechecks document access when the ticket is redeemed.
- The ticket is short-lived but is not a persistent document URL.
- The bridge downloads a working copy to the user's local profile before launching Office.
- **Edits made to that local working copy are not automatically uploaded back into SmartDMS.** Use the existing SmartDMS upload/version workflow to store an edited copy. Automatic check-in/version conflict handling is a separate feature.
- The website still works without the companion. Users can use the existing preview/download actions instead.
- This first companion build targets Windows. macOS/Linux desktop handlers are not included.
