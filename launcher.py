
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
import subprocess
import threading
import queue
import sys
import os
import re
import time
import urllib.request
import webbrowser
import shutil

BASE = Path(__file__).resolve().parent

# -----------------------------
# SERVER MODE
# -----------------------------

if "--server" in sys.argv:

    from app import app, ROOT, get_folder, is_safe_entry
    from flask import request, jsonify, send_file
    from waitress import serve
    import hmac
    import html

    SITE_NAME = os.environ.get(
        "FILESHARE_NAME", "FileShare"
    )

    ALLOW_UPLOAD = (
        os.environ.get("FILESHARE_UPLOAD") == "1"
    )

    ALLOW_BROWSE = (
        os.environ.get("FILESHARE_BROWSE") == "1"
    )

    ALLOW_DOWNLOAD = (
        os.environ.get("FILESHARE_DOWNLOAD") == "1"
    )

    PASSWORD = os.environ.get(
        "FILESHARE_PASSWORD", ""
    )

    @app.before_request
    def permissions():

        if PASSWORD:
            auth = request.authorization

            if (
                not auth
                or not hmac.compare_digest(
                    (auth.password or "").encode(),
                    PASSWORD.encode()
                )
            ):
                return (
                    "Password required",
                    401,
                    {
                        "WWW-Authenticate":
                            'Basic realm="FileShare"',
                        "Cache-Control": "no-store"
                    }
                )

        if request.method == "POST" and not ALLOW_UPLOAD:
            return jsonify(
                error="Uploads are disabled"
            ), 403

        if not ALLOW_BROWSE:

            if (
                request.path == "/api/list"
                and request.args.get("path")
            ):
                return jsonify(
                    error="Folder navigation disabled"
                ), 403

            if request.path == "/api/start":

                data = request.get_json(silent=True) or {}

                if data.get("path"):
                    return jsonify(
                        error="Folder navigation disabled"
                    ), 403

    @app.get("/api/download")
    def download():

        if not ALLOW_DOWNLOAD:
            return jsonify(
                error="Downloads disabled"
            ), 403

        relative = request.args.get("path", "")
        filename = request.args.get("file", "")

        if (
            not filename
            or filename.startswith(".")
            or "/" in filename
            or "\\" in filename
            or ":" in filename
            or filename.endswith((" ", "."))
        ):
            return jsonify(
                error="Invalid filename"
            ), 400

        if relative and not ALLOW_BROWSE:
            return jsonify(
                error="Navigation disabled"
            ), 403

        try:

            folder = get_folder(relative)
            file = folder / filename

            if (
                not is_safe_entry(file)
                or not file.is_file()
                or not file.resolve().is_relative_to(ROOT)
            ):
                return jsonify(
                    error="File unavailable"
                ), 404

            return send_file(
                file,
                as_attachment=True,
                download_name=file.name,
                mimetype="application/octet-stream"
            )

        except (ValueError, OSError):
            return jsonify(
                error="File unavailable"
            ), 404

    def custom_home():

        content = (
            BASE / "index.html"
        ).read_text(encoding="utf-8")

        # Retain the original JavaScript and use
        # safe text insertion for the website name.

        import json

        safe_name = json.dumps(
            SITE_NAME
        ).replace("<", "\\u003c")

        content = content.replace(
            'loadFolder("");\n\n</script>',
            'loadFolder("");\n\n</script>'
        )

        content = content.replace(
            '"TechPress"', safe_name
        )

        content = content.replace(
            "<title>TechPress</title>",
            "<title>" + html.escape(SITE_NAME) + "</title>"
        )

        content = content.replace(
            "            TechPress",
            "            " + html.escape(SITE_NAME)
        )

        if not ALLOW_UPLOAD:

            content = content.replace(
                "</head>",
                "<style>"
                "#uploadButton,#dropzone{display:none}"
                "</style></head>"
            )

        if not ALLOW_BROWSE:

            content = content.replace(
                'const folder = item.type === "folder";',
                '''
                const folder = item.type === "folder";
                if (folder) return;
                '''
            )

        if ALLOW_DOWNLOAD:

            content = content.replace(
                "row.append(name, size, date, arrow);",
                '''
                if (!folder) {
                    const link = document.createElement("a");
                    link.textContent = "↓";
                    link.title = "Download file";
                    link.style.color = "black";
                    link.href =
                        "/api/download?path=" +
                        encodeURIComponent(currentPath) +
                        "&file=" +
                        encodeURIComponent(item.name);
                    arrow.appendChild(link);
                }

                row.append(name, size, date, arrow);
                '''
            )

        return content

    app.view_functions["home"] = custom_home

    serve(
        app,
        host="127.0.0.1",
        port=8000,
        threads=8
    )

    sys.exit()


# -----------------------------
# DESKTOP APPLICATION
# -----------------------------

BG = "#ffffff"
FG = "#171717"
BORDER = "#dddddd"
GRAY = "#777777"

window = tk.Tk()
window.title("FileShare")
window.geometry("560x760")
window.minsize(480, 700)
window.configure(bg=BG)

server_process = None
tunnel_process = None

events = queue.Queue()
generation = 0
running = False

name_var = tk.StringVar(value="FileShare")

folder_var = tk.StringVar(value="")

link_var = tk.StringVar()
status_var = tk.StringVar(value="Server offline")

browse_var = tk.BooleanVar(value=True)
upload_var = tk.BooleanVar(value=True)
download_var = tk.BooleanVar(value=False)
password_enabled = tk.BooleanVar(value=False)
password_var = tk.StringVar()

controls = []

main = tk.Frame(window, bg=BG)
main.pack(fill="both", expand=True, padx=28, pady=22)


def label(text, size=10, color=FG, bold=False):

    return tk.Label(
        main,
        text=text,
        bg=BG,
        fg=color,
        anchor="w",
        font=(
            "Segoe UI",
            size,
            "bold" if bold else "normal"
        )
    )


def divider():

    tk.Frame(
        main,
        height=1,
        bg=BORDER
    ).pack(fill="x", pady=14)


def entry(parent, variable, readonly=False, secret=False):

    return tk.Entry(
        parent,
        textvariable=variable,
        font=("Segoe UI", 11),
        relief="solid",
        bd=1,
        bg=BG,
        fg=FG,
        readonlybackground="#f7f7f7",
        show="*" if secret else "",
        state="readonly" if readonly else "normal"
    )


def button(parent, text, command, primary=False):

    return tk.Button(
        parent,
        text=text,
        command=command,
        font=("Segoe UI", 10),
        bg=FG if primary else BG,
        fg=BG if primary else FG,
        activebackground="#444444" if primary else "#eeeeee",
        activeforeground=BG if primary else FG,
        relief="flat" if primary else "solid",
        bd=0 if primary else 1,
        padx=15,
        pady=9,
        cursor="hand2"
    )


def choose_folder():

    path = filedialog.askdirectory(
        initialdir=folder_var.get()
    )

    if path:
        folder_var.set(
            str(Path(path))
        )


label("FileShare", 26, bold=True).pack(fill="x")

label(
    "Share files directly from your computer.",
    10,
    GRAY
).pack(fill="x", pady=(4, 12))

status_label = tk.Label(
    main,
    textvariable=status_var,
    font=("Segoe UI", 10, "bold"),
    bg="#f3f3f3",
    fg=FG,
    anchor="w",
    padx=12,
    pady=10
)

status_label.pack(fill="x")

divider()

label("Website name", bold=True).pack(fill="x")

name_entry = entry(main, name_var)
name_entry.pack(fill="x", ipady=8, pady=(6, 14))
controls.append(name_entry)

label("Folder to share", bold=True).pack(fill="x")

folder_row = tk.Frame(main, bg=BG)
folder_row.pack(fill="x", pady=(6, 8))

folder_entry = entry(folder_row, folder_var)

folder_entry.pack(
    side="left",
    fill="x",
    expand=True,
    ipady=8
)

controls.append(folder_entry)

browse_button = button(
    folder_row,
    "Browse",
    choose_folder
)

browse_button.pack(side="right", padx=(8, 0))
controls.append(browse_button)

divider()

label(
    "Visitor permissions",
    12,
    bold=True
).pack(fill="x")


def toggle_password():

    password_entry.configure(
        state="normal"
        if password_enabled.get()
        else "disabled"
    )


def checkbox(text, variable, command=None):

    control = tk.Checkbutton(
        main,
        text=text,
        variable=variable,
        command=command,
        bg=BG,
        fg=FG,
        activebackground=BG,
        activeforeground=FG,
        selectcolor=BG,
        font=("Segoe UI", 10),
        anchor="w"
    )

    control.pack(fill="x", pady=3)
    controls.append(control)


checkbox("Navigate folders", browse_var)
checkbox("Upload files", upload_var)
checkbox("Download files", download_var)

checkbox(
    "Require password",
    password_enabled,
    toggle_password
)

password_entry = entry(
    main,
    password_var,
    secret=True
)

password_entry.pack(fill="x", ipady=6, pady=5)
password_entry.configure(state="disabled")

divider()

label("Public link", bold=True).pack(fill="x")

link_row = tk.Frame(main, bg=BG)
link_row.pack(fill="x", pady=8)

link_entry = entry(
    link_row,
    link_var,
    readonly=True
)

link_entry.pack(
    side="left",
    fill="x",
    expand=True,
    ipady=8
)


def copy_link():

    if not link_var.get():
        return

    window.clipboard_clear()
    window.clipboard_append(link_var.get())

    status_var.set("Public link copied")


copy_button = button(
    link_row,
    "Copy",
    copy_link
)

copy_button.pack(side="right", padx=(8, 0))
copy_button.configure(state="disabled")


def open_website():

    if link_var.get():
        webbrowser.open(link_var.get())


def lock_settings(locked):

    for control in controls:

        control.configure(
            state="disabled" if locked else "normal"
        )

    password_entry.configure(
        state="disabled"
        if locked or not password_enabled.get()
        else "normal"
    )


def terminate(process):

    if process and process.poll() is None:

        process.terminate()

        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def stop_sharing():

    global server_process
    global tunnel_process
    global running
    global generation

    generation += 1
    running = False

    terminate(tunnel_process)
    terminate(server_process)

    tunnel_process = None
    server_process = None

    status_var.set("Server offline")
    link_var.set("")

    lock_settings(False)

    start_button.configure(
        text="Start sharing",
        command=start_sharing
    )

    copy_button.configure(state="disabled")
    open_button.configure(state="disabled")


def read_tunnel(process, token):

    for line in process.stdout:

        match = re.search(
            r"https://[a-z0-9-]+\.trycloudflare\.com",
            line
        )

        if match:

            events.put((
                token,
                "link",
                match.group(0)
            ))

    events.put((
        token,
        "error",
        "Cloudflare Tunnel disconnected."
    ))


def wait_for_server(process, token):

    for attempt in range(60):

        if process.poll() is not None:

            events.put((
                token,
                "error",
                "Python server could not start."
            ))

            return

        try:

            urllib.request.urlopen(
                "http://127.0.0.1:8000",
                timeout=1
            ).close()

            events.put((token, "ready", ""))
            return

        except urllib.error.HTTPError as error:

            if error.code == 401:
                events.put((token, "ready", ""))
                return

        except Exception:
            pass

        time.sleep(0.25)

    events.put((
        token,
        "error",
        "Server startup timed out."
    ))


def start_sharing():

    global running
    global generation
    global server_process

    if running:
        return

    if not folder_var.get().strip():
        messagebox.showerror(
            "FileShare",
            "Please select a folder first."
        )
        return

    folder = Path(folder_var.get().strip())

    if not folder.is_dir():

        messagebox.showerror(
            "FileShare",
            "Please select a valid folder."
        )

        return

    folder = folder.resolve()

    if folder.parent == folder:

        messagebox.showerror(
            "FileShare",
            "Do not share an entire drive."
        )

        return

    if (
        folder == BASE
        or BASE.is_relative_to(folder)
        or folder.is_relative_to(BASE)
    ):

        messagebox.showerror(
            "FileShare",
            "Select a folder outside the server project."
        )

        return

    if not shutil.which("cloudflared"):

        messagebox.showerror(
            "FileShare",
            "Cloudflare Tunnel is not installed "
            "or is not available in PATH."
        )

        return

    password = (
        password_var.get()
        if password_enabled.get()
        else ""
    )

    if password_enabled.get() and len(password) < 12:

        messagebox.showerror(
            "FileShare",
            "Use a password of at least 12 characters."
        )

        return

    if not password:

        confirmed = messagebox.askyesno(
            "Public access",
            "Anyone with the public link can access "
            "the enabled features.\n\n"
            "Share this folder?\n\n" + str(folder)
        )

        if not confirmed:
            return

    # Check whether port 8000 is already in use.

    import socket

    try:

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 8000))

    except OSError:

        messagebox.showerror(
            "FileShare",
            "Port 8000 is already in use. "
            "Stop the old Python server first."
        )

        return

    env = os.environ.copy()

    env.update({
        "FILESHARE_ROOT": str(folder),
        "FILESHARE_NAME":
            name_var.get().strip() or "FileShare",
        "FILESHARE_BROWSE":
            "1" if browse_var.get() else "0",
        "FILESHARE_UPLOAD":
            "1" if upload_var.get() else "0",
        "FILESHARE_DOWNLOAD":
            "1" if download_var.get() else "0",
        "FILESHARE_PASSWORD": password
    })

    generation += 1
    token = generation
    running = True

    lock_settings(True)

    start_button.configure(
        text="Stop sharing",
        command=stop_sharing
    )

    status_var.set("Starting local server...")

    try:

        server_process = subprocess.Popen(
            [
                sys.executable,
                str(BASE / "launcher.py"),
                "--server"
            ],
            cwd=BASE,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW
        )

    except OSError as error:

        stop_sharing()
        messagebox.showerror("FileShare", str(error))
        return

    threading.Thread(
        target=wait_for_server,
        args=(server_process, token),
        daemon=True
    ).start()


def start_tunnel(token):

    global tunnel_process

    status_var.set("Generating public link...")

    try:

        tunnel_process = subprocess.Popen(
            [
                "cloudflared",
                "tunnel",
                "--url",
                "http://127.0.0.1:8000"
            ],
            cwd=BASE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        threading.Thread(
            target=read_tunnel,
            args=(tunnel_process, token),
            daemon=True
        ).start()

    except OSError as error:

        events.put((
            token,
            "error",
            str(error)
        ))


def process_events():

    while True:

        try:
            token, kind, value = events.get_nowait()

        except queue.Empty:
            break

        if token != generation or not running:
            continue

        if kind == "ready":

            start_tunnel(token)

        elif kind == "link":

            link_var.set(value)
            status_var.set("Server online — link generated")

            copy_button.configure(state="normal")
            open_button.configure(state="normal")

        elif kind == "error":

            stop_sharing()

            messagebox.showerror(
                "FileShare",
                value
            )

    if (
        running
        and server_process
        and server_process.poll() is not None
    ):

        stop_sharing()
        status_var.set("Python server stopped unexpectedly")

    window.after(200, process_events)


start_button = button(
    main,
    "Start sharing",
    start_sharing,
    primary=True
)

start_button.pack(fill="x", pady=(12, 8))

open_button = button(
    main,
    "Open website",
    open_website
)

open_button.pack(fill="x")
open_button.configure(state="disabled")

label(
    "Original files. No compression. No monthly fees.",
    9,
    GRAY
).pack(fill="x", pady=(18, 4))


def close_window():

    stop_sharing()
    window.destroy()


window.protocol("WM_DELETE_WINDOW", close_window)

window.after(200, process_events)
window.mainloop()
