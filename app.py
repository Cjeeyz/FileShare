
from flask import Flask, request, jsonify, send_file
from waitress import serve
from pathlib import Path
from werkzeug.utils import secure_filename
from threading import Lock
import uuid
import shutil
import time
import os
import stat

app = Flask(__name__)

ROOT = Path(os.environ["FILESHARE_ROOT"]).resolve()
ROOT.mkdir(parents=True, exist_ok=True)

TEMP = ROOT / ".partial_uploads"
TEMP.mkdir(exist_ok=True)

CHUNK_SIZE = 8 * 1024 * 1024
MAX_FILE_SIZE = 20 * 1024**3
MIN_FREE_SPACE = 2 * 1024**3
SESSION_TIMEOUT = 3600

app.config["MAX_CONTENT_LENGTH"] = CHUNK_SIZE + 1024

uploads = {}
lock = Lock()


def is_safe_entry(path):
    try:
        info = path.lstat()

        if path.is_symlink():
            return False

        if getattr(info, "st_file_attributes", 0) & 0x400:
            return False

        return (
            stat.S_ISDIR(info.st_mode)
            or stat.S_ISREG(info.st_mode)
        )

    except OSError:
        return False


def get_folder(relative=""):
    current = ROOT

    if relative:
        parts = relative.split("/")

        for part in parts:
            if (
                not part
                or part in (".", "..")
                or part.startswith(".")
                or "\\" in part
                or ":" in part
                or part.endswith((" ", "."))
            ):
                raise ValueError("Invalid folder")

            current = current / part

            if not is_safe_entry(current):
                raise ValueError("Invalid folder")

            if not current.is_dir():
                raise ValueError("Folder does not exist")

    current = current.resolve()

    if not current.is_relative_to(ROOT):
        raise ValueError("Invalid folder")

    return current


def cleanup():
    now = time.time()

    for uid, info in list(uploads.items()):
        if now - info["updated"] > SESSION_TIMEOUT:
            info["temp"].unlink(missing_ok=True)
            del uploads[uid]


@app.get("/")
def home():
    return send_file(
        Path(__file__).parent / "index.html"
    )


@app.get("/api/list")
def list_folder():
    relative = request.args.get("path", "")

    try:
        folder = get_folder(relative)
    except (ValueError, OSError):
        return jsonify(error="Folder not available"), 400

    items = []

    try:
        for entry in folder.iterdir():

            if entry.name.startswith("."):
                continue

            if not is_safe_entry(entry):
                continue

            try:
                is_folder = entry.is_dir()
                info = entry.stat()

                items.append({
                    "name": entry.name,
                    "type": "folder" if is_folder else "file",
                    "size": 0 if is_folder else info.st_size,
                    "modified": info.st_mtime
                })

            except OSError:
                continue

    except OSError:
        return jsonify(error="Unable to read folder"), 403

    items.sort(
        key=lambda x: (
            x["type"] != "folder",
            x["name"].lower()
        )
    )

    response = jsonify(
        path=relative,
        items=items
    )

    response.headers["Cache-Control"] = "no-store"

    return response


@app.post("/api/start")
def start():
    data = request.get_json(silent=True) or {}

    relative = str(data.get("path", ""))

    filename = secure_filename(
        str(data.get("filename", ""))
    )[:200]

    try:
        size = int(data.get("size", -1))
        folder = get_folder(relative)
    except (ValueError, TypeError, OSError):
        return jsonify(error="Invalid upload"), 400

    if not filename or filename.startswith("."):
        return jsonify(error="Invalid filename"), 400

    if not 0 <= size <= MAX_FILE_SIZE:
        return jsonify(error="Maximum file size is 20 GB"), 400

    with lock:
        cleanup()

        if len(uploads) >= 50:
            return jsonify(error="Too many uploads"), 429

        reserved = sum(
            u["size"] - u["received"]
            for u in uploads.values()
        )

        if shutil.disk_usage(TEMP).free < (
            size + reserved + MIN_FREE_SPACE
        ):
            return jsonify(error="Not enough storage"), 507

        uid = uuid.uuid4().hex
        temp = TEMP / (uid + ".part")
        temp.touch(exist_ok=False)

        uploads[uid] = {
            "path": relative,
            "filename": filename,
            "size": size,
            "received": 0,
            "temp": temp,
            "updated": time.time()
        }

    return jsonify(id=uid)


@app.post("/api/chunk/<uid>")
def chunk(uid):

    try:
        offset = int(
            request.headers.get("X-Offset", "-1")
        )
    except ValueError:
        return jsonify(error="Invalid offset"), 400

    content = request.get_data()

    if offset < 0:
        return jsonify(error="Invalid offset"), 400

    if not content or len(content) > CHUNK_SIZE:
        return jsonify(error="Invalid chunk"), 400

    with lock:
        info = uploads.get(uid)

        if not info:
            return jsonify(error="Upload expired"), 404

        received = info["received"]

        if (
            offset < received
            and offset + len(content) <= received
        ):
            return jsonify(received=received)

        if offset != received:
            return jsonify(error="Incorrect position"), 409

        if received + len(content) > info["size"]:
            return jsonify(error="File too large"), 400

        if shutil.disk_usage(TEMP).free < (
            len(content) + MIN_FREE_SPACE
        ):
            return jsonify(error="Storage is full"), 507

        with info["temp"].open("r+b") as file:
            file.seek(received)
            file.write(content)
            file.truncate(received + len(content))

        info["received"] += len(content)
        info["updated"] = time.time()

        return jsonify(received=info["received"])


@app.post("/api/finish/<uid>")
def finish(uid):

    with lock:
        info = uploads.get(uid)

        if not info:
            return jsonify(error="Upload not found"), 404

        if info["received"] != info["size"]:
            return jsonify(error="Upload incomplete"), 400

        try:
            folder = get_folder(info["path"])
        except (ValueError, OSError):
            return jsonify(error="Destination unavailable"), 400

        original = folder / info["filename"]
        destination = original
        count = 1

        while True:

            try:
                os.rename(info["temp"], destination)
                break

            except FileExistsError:
                destination = folder / (
                    f"{original.stem}_{count}{original.suffix}"
                )
                count += 1

            except OSError:
                return jsonify(error="Unable to save file"), 500

        del uploads[uid]

    print("Saved:", destination, flush=True)

    return jsonify(
        success=True,
        filename=destination.name
    )


if __name__ == "__main__":

    print("=" * 45)
    print("TechPress File Server")
    print("Storage:", ROOT)
    print("Folder navigation: Enabled")
    print("All file formats: Enabled")
    print("Password: Not required")
    print("Server: http://127.0.0.1:8000")
    print("=" * 45)

    serve(
        app,
        host="127.0.0.1",
        port=8000,
        threads=8
    )
