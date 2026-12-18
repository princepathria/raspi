"""Capture transient Pi jobs outside the container and system journal."""

import codecs
import json
import os
import re
import selectors
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path("/run/homelab-jobs")
LIMIT = 4 * 1024**2
PAGE = 8192
RETENTION = 900


def cleanup():
    now = time.time()
    for folder in ROOT.glob("[0-9a-f]" * 32):
        try:
            done = folder / "done"
            expires = (done.stat().st_mtime + RETENTION if done.exists()
                       else folder.stat().st_mtime + 3700)
            if now >= expires:
                shutil.rmtree(folder)
        except FileNotFoundError:
            pass


def reap():
    while True:
        cleanup()
        time.sleep(60)


def allocate():
    ROOT.mkdir(mode=0o700, exist_ok=True)
    cleanup()
    entries = list(ROOT.iterdir())
    if len(entries) >= 16:
        finished = [p for p in entries if (p / "done").exists()]
        if not finished:
            raise RuntimeError("All job slots busy")
        shutil.rmtree(min(finished, key=lambda p: (p / "done").stat().st_mtime))
    folder = ROOT / uuid.uuid4().hex
    folder.mkdir(mode=0o700)
    for name in ("stdout", "stderr"):
        (folder / name).touch(mode=0o600)
    return folder


def capture(folder, argv):
    # Keep draining both pipes after hitting the retention limit.
    with (folder / "stdout").open("wb", buffering=0) as out, (
        folder / "stderr"
    ).open("wb", buffering=0) as err, selectors.DefaultSelector() as sel:
        try:
            with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE) as proc:
                sel.register(proc.stdout, selectors.EVENT_READ, out)
                sel.register(proc.stderr, selectors.EVENT_READ, err)
                truncated = set()
                while sel.get_map():
                    for key, _ in sel.select():
                        block = os.read(key.fd, 65536)
                        if not block:
                            sel.unregister(key.fd)
                            continue
                        room = LIMIT - key.data.tell()
                        if room > 0:
                            key.data.write(block[:room])
                        if len(block) > room and key.fd not in truncated:
                            (folder / (Path(key.data.name).name + ".truncated")).touch()
                            truncated.add(key.fd)
                code = proc.wait()
        except OSError as exc:
            err.write(f"Execution failed: {exc.strerror}".encode())
            code = 127
    tmp = folder / "result"
    tmp.write_text(json.dumps(code))
    tmp.replace(folder / "done")


def read(job, cursor="0:0", wait=0):
    if not re.fullmatch("[0-9a-f]{32}", job) or not re.fullmatch(r"[0-9]{1,7}:[0-9]{1,7}", cursor):
        return {"error": "Invalid job or cursor."}
    folder = ROOT / job
    if not folder.is_dir():
        return {"error": "Unknown or expired Pi job. Check state before retrying."}
    done = folder / "done"
    deadline = time.monotonic() + wait
    while not done.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    finished = done.exists()
    result = dict(job=job, state="finished" if finished else "running",
                  exit_code=json.loads(done.read_text()) if finished else None)
    offsets = []
    more = False
    for stream, pos in zip(("stdout", "stderr"), map(int, cursor.split(":"))):
        with (folder / stream).open("rb") as f:
            f.seek(pos)
            data = f.read(PAGE + 1)
        more |= len(data) > PAGE
        chunk = data[:PAGE]
        if len(data) > PAGE or not finished:
            # Don't split a UTF-8 character between pages.
            _, used = codecs.utf_8_decode(chunk, "replace", False)
            chunk = chunk[:used]
        result[stream] = chunk.decode(errors="replace")
        result[stream + "_truncated"] = (folder / (stream + ".truncated")).exists()
        offsets.append(str(pos + len(chunk)))
    if not finished and time.time() - folder.stat().st_mtime > 3605:
        result["state"] = "timed out or interrupted"
    if more or result["state"] == "running":
        result["next_cursor"] = ":".join(offsets)
    return result


if __name__ == "__main__":
    os.umask(0o077)
    capture(ROOT / sys.argv[1], sys.argv[2:])
