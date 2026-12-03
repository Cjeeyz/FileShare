# FileShare

FileShare is a lightweight Windows desktop application for sharing local folders over the internet. It uses Python, Flask, Waitress, Tkinter, and Cloudflare Quick Tunnels to let visitors browse, upload, and optionally download files directly from a host computer using a web browser.

Originally developed to simplify sharing raw footage and project assets for a school video production, FileShare can also be used for general file transfers and team collaboration without relying on cloud storage.

## Features

- Desktop control panel with a flat black-and-white interface.
- Select a local folder and customize the website name without editing source code.
- Generate a temporary public HTTPS link and copy it to the clipboard.
- Browse nested folders, search filenames, and view file sizes and modification dates.
- Upload multiple files of any format, including drag-and-drop uploads.
- Chunked uploads with progress, transfer speed, and retry support.
- Download individual files or entire folders as ZIP archives when permitted.
- Preserve original file contents without video re-encoding or quality loss.
- Optional password protection and configurable visitor permissions.
- Duplicate filename protection and minimum free-space safeguards.
- Start and stop sharing from the desktop application.

## Technology stack

| Technology | Purpose |
| --- | --- |
| Python | Application logic and file handling |
| Flask | Web application and API |
| Waitress | Local WSGI server |
| Tkinter | Windows desktop interface |
| HTML, CSS, JavaScript | Browser-based file manager |
| Cloudflare Quick Tunnel | Temporary public HTTPS access |
| Python `zipfile` | Streaming folder ZIP downloads |

## Project structure

```text
FileShare/
├── app.py          # File browsing and chunked upload API
├── index.html      # Browser interface
├── launcher.py     # Desktop controls, permissions and tunnel management
├── FileShare.bat   # Windows launch shortcut
└── README.md      # Project documentation
```

## Requirements

- Windows 10 or 11
- Standard Windows Python installation with Tkinter
- Flask and Waitress
- Cloudflare `cloudflared` installed and available on PATH
- Internet connection and sufficient local storage

## Installation

Clone or download this repository, then open PowerShell in the project directory.

Install the Python dependencies:

```powershell
py -m pip install flask waitress
```

Install Cloudflare Tunnel:

```powershell
winget install --id Cloudflare.cloudflared -e
```

Restart the terminal if needed, then verify the installation:

```powershell
py --version
py -m tkinter
cloudflared --version
```

Close the Tkinter test window before continuing.

## Usage

1. Double-click `FileShare.bat`, or run `py launcher.py` in PowerShell.
2. Enter a website name.
3. Click **Browse** and select the folder you want to share.
4. Configure visitor permissions and optional password protection.
5. Click **Start sharing**.
6. Test the generated public link in a browser before sharing it with visitors.
7. Copy the link and send it to trusted recipients.
8. Click **Stop sharing** when transfers are complete.

Visitors do not need to install any software or create an account. The host computer must remain powered on, connected to the internet, and awake throughout the session.

Launch through `launcher.py` rather than directly through `app.py`: the launcher supplies the selected folder and permissions through environment variables.

## Visitor permissions

| Setting | Behavior |
| --- | --- |
| Navigate folders | Allows visitors to open nested folders. Disabling this does not necessarily hide root-level filenames. |
| Upload files | Allows visitors to upload files into permitted folders. |
| Download files | Enables individual file downloads and folder ZIP downloads when folder navigation is also enabled. |
| Require password | Enables HTTP Basic authentication using the configured password. |

Remote file deletion, renaming, and folder creation are not provided. Create and organize folders locally using Windows File Explorer.

## How it works

```mermaid
flowchart LR
    A[Visitor browser] <-->|HTTPS| B[Cloudflare Quick Tunnel]
    B <-->|Local HTTP| C[Flask / Waitress]
    C <--> D[Selected local folder]
    E[Tkinter desktop launcher] --> C
    E --> B
```

The server listens on `127.0.0.1:8000`. Cloudflare forwards public requests to the local server without requiring manual router port forwarding.

Uploads are transferred in 8 MiB chunks, with a configured maximum of 20 GiB per file and a 2 GiB minimum free-space safeguard. Interrupted chunks can be retried during an active upload session. Completed uploads are saved to the selected folder, with duplicate names adjusted to avoid overwriting existing files.

Folder downloads use streaming ZIP archives with `ZIP_STORED` and ZIP64 support. The files are packaged without compression or re-encoding, and a complete temporary ZIP archive is not required on the host. Successfully extracted files retain their original contents.

## Troubleshooting

### Public link cannot be reached / Cloudflare Error 1016

Check that FileShare is running and open the local address:

```text
http://127.0.0.1:8000
```

If the local website works, stop and restart sharing to obtain a fresh public link. Quick Tunnel URLs are temporary and may not be immediately accessible.

To diagnose tunnel connectivity, keep the local server running and try the following in another terminal:

```powershell
cloudflared tunnel --protocol http2 --url http://127.0.0.1:8000
```

Check for a registered tunnel connection and test the newly generated URL. Stop the diagnostic tunnel with `Ctrl+C` when finished. If HTTP/2 resolves the issue, the same `--protocol http2` option can be added to the tunnel command in `launcher.py`.

### Python or pip is not recognized

Use the standard Windows Python launcher (`py`) instead of an unrelated Python installation on PATH. Reinstall or repair Python if necessary.

### Port 8000 is already in use

Stop any previous FileShare or Python server instance before starting a new sharing session.

### Upload or download interrupted

Check the internet connection, available storage, and whether the host computer entered sleep mode. Restart the affected transfer if necessary.

## Security and privacy

FileShare is intended for temporary sharing among trusted recipients, not as a hardened public hosting service.

- Share only a dedicated project folder, never an entire drive or a directory containing secrets.
- Without password protection, anyone who obtains the link can use the enabled permissions.
- Enable downloads only if recipients are allowed to access the original files.
- Arbitrary file uploads may contain malware. Keep antivirus protection enabled and do not execute untrusted files.
- The application includes path-boundary checks and excludes symbolic links, reparse points, and dot-prefixed entries from normal browsing.
- Stop sharing when it is no longer needed. Cloudflare provides the public HTTPS connection; files are stored on the host rather than in a cloud storage account.

## Known limitations

- Quick Tunnel URLs generally change each time sharing is restarted and have no guaranteed uptime.
- A generated URL does not necessarily mean the public website is reachable; test it before distribution.
- Transfer speeds depend on the host and visitor internet connections.
- Uploads do not resume across browser closures or server restarts.
- Incomplete uploads may leave temporary files that require cleanup while the server is stopped.
- Streamed ZIP downloads may not display a total download size in advance. Avoid modifying source files during archiving.
- Filenames may be sanitized for Windows compatibility.
- Desktop settings are not persisted between launches in the current implementation.
- The application is designed for small-group use and has not undergone a formal security audit or production-scale testing.

## Contributing

Suggestions, bug reports, and improvements are welcome through GitLab issues and merge requests. Do not include private files, credentials, or active sharing links in reports or commits.
