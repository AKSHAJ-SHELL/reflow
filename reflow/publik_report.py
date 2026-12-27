"""Report a Bug: what a report holds and how it is sent. OWNER: AGENT (task Z-05).

publik's rules for it: https://publikhq.com/skills/bug-button.md. Three places use this file:
`reflow bug`, the TUI's form (reflow/tui/report.py), and the web pages' button, whose page is
publik's own module (web/src/publik-report.js) and sends through `add_report_route`.

Must never
----------
- send anything before the person presses send, or that the form didn't show them,
- put a key, a path, a file name, a part number or the person's request in the "Also sent" lines,
- need a sign-in: a person who can't sign in must be able to report that.
"""
import json
import os
import platform
import re
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from reflow import publik
from reflow.publik import APP_SLUG, APP_VERSION

APP_NAME = "reflow"
TITLE = "Report a Bug"
REPORT_URL = f"{publik.ORIGIN}/api/report"
LEAST, MOST, SHOTS = 10, 4000, 3
SHOT_BYTES, BODY_BYTES = 3_900_000, 4_000_000     # publik takes 4 MB for the whole report
FAILED = "The report was not sent. Check your internet connection and try again."
THANKS = f"Report sent. Thank you. It is now with the people who build {APP_NAME}."
KEY_NOTE = "The publik key of this computer goes with it too, so publik can answer to your account."
TIMEOUT_S = 60


# --- what goes in a report ----------------------------------------------------

_SCRUB = (
    (re.compile(r"Bearer\s+\S+", re.I), "<key>"),
    (re.compile(r"(?:pk_|pat_|pbt_|\bsk[-_]|\bgh[a-z]_)[\w.~+/=-]+"), "<key>"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<email>"),
    (re.compile(r"(?<!\w)(['\"`]).*?\1"), "<text>"),
    (re.compile(r"(?:file://|~[\\/]|\b[A-Za-z]:[\\/]|(?<![\w<])/(?=\w))[^\"'`<>|:]*"), "<path>"),
    (re.compile(r"\S+\.(?=[a-z])\w{2,10}\b"), "<file>"),
    # Part numbers and other names: a word with a digit, a capital inside it, or all capitals.
    (re.compile(r"[^\s<>]*\d[^\s<>:]*|\b\w*[a-z]\w*[A-Z]\w*|\b[A-Z]{5,}\b"), "<name>"),
)


def clean(text) -> str:
    """An error line without keys, paths, file names, part numbers, or what the person typed.

    What follows ": " is usually the detail (a list of parts, a file), so only the first clause stays."""
    text = " ".join(str(text or "").split())[:1000]
    for pattern, stand_in in _SCRUB:
        text = pattern.sub(stand_in, text)
    clauses = [c.strip() for c in re.split(r":\s|:$", text)]
    return next((c for c in clauses if re.sub(r"<\w+>", "", c).strip(" ,;")), "")[:160]


def _system() -> str:
    if sys.platform == "darwin":
        return f"macOS {platform.mac_ver()[0]}".strip()
    return f"{platform.system()} {platform.release()}".strip()


def details(*, pages=(), errors=(), size="") -> str:
    """The "Also sent" lines: at most 950 characters. `pages` are fixed names, never titles."""
    steps = [p for i, p in enumerate(pages) if i == 0 or p != pages[i - 1]][-8:]
    said = list(dict.fromkeys(filter(None, map(clean, errors))))[-5:]
    lines = [f"{APP_NAME} {APP_VERSION} on {_system()}" + (f", {size}" if size else "")]
    if steps:
        lines.append("Pages: " + " > ".join(p[:40] for p in steps))
    if said:
        lines.append("Messages: " + " | ".join(said))
    return "\n".join(lines)[:950]


def problem(text: str, email: str = "") -> str:
    """Why this report can't be sent yet, or ""."""
    n = len(text.strip())
    if n < LEAST:
        return f"Write at least {LEAST} characters about what went wrong."
    if n > MOST:
        return f"That's {n} characters; the most is {MOST}."
    if email.strip() and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()):
        return "Check the email address."
    return ""


def _picture(path) -> tuple[bytes, str]:
    """(bytes, extension). Raises ValueError with a sentence for the person."""
    path = Path(path).expanduser()
    try:
        if path.stat().st_size > SHOT_BYTES:
            raise ValueError(f"{path.name} is over {SHOT_BYTES / 1e6:.1f} MB. Send a smaller screenshot.")
        data = path.read_bytes()
    except OSError:
        raise ValueError(f"Can't open {path.name}.") from None
    for start, ext in ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg")):
        if data.startswith(start):
            return data, ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return data, "webp"
    raise ValueError(f"{path.name} isn't a PNG, JPEG or WebP picture.")


# --- the call -----------------------------------------------------------------

def _key() -> str | None:
    key = os.environ.get("PUBLIK_API_KEY") or (publik.read_credential() or {}).get("key")
    return key if str(key).startswith("pk_") else None


def forward(body: bytes, content_type: str) -> bytes:
    """POST a finished form to publik, with this computer's publik key when it has one."""
    key = _key()
    headers = {"Content-Type": content_type, "User-Agent": "publik-report",
               **({"Authorization": f"Bearer {key}"} if key else {})}
    try:
        request = urllib.request.Request(REPORT_URL, body, headers)
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as answer:
            return answer.read()
    except urllib.error.HTTPError as error:
        return error.read()
    except OSError:
        return b'{"ok": false}'


def send(text: str, *, email: str = "", screenshots=(), also: str = "") -> tuple[bool, str]:
    """(True, "") when publik has it, else (False, a sentence for the person)."""
    why = problem(text, email)
    if why:
        return False, why
    if len(screenshots) > SHOTS:
        return False, f"At most {SHOTS} screenshots."
    try:
        pictures = [_picture(p) for p in screenshots]
    except ValueError as exc:
        return False, str(exc)

    description = "\r\n".join(f"{text.strip()}\n\n{also}".strip().splitlines())[:5000]
    fields = {"appSlug": APP_SLUG, "surface": "in_app", "appVersion": APP_VERSION,
              "platform": publik.OS or "linux", "description": description, "email": email.strip()}
    boundary = uuid.uuid4().hex
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
             for name, value in fields.items() if value]
    for i, (data, ext) in enumerate(pictures, 1):    # numbered: a file's own name can say too much
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="screenshots"; '
                     f'filename="screenshot-{i}.{ext}"\r\nContent-Type: image/{ext}\r\n\r\n'.encode() + data + b"\r\n")
    body = b"".join(parts) + f"--{boundary}--\r\n".encode()
    if len(body) > BODY_BYTES:
        return False, f"The screenshots are over {BODY_BYTES // 1_000_000} MB together. Send fewer or smaller ones."
    try:
        answer = json.loads(forward(body, f"multipart/form-data; boundary={boundary}"))
    except ValueError:
        answer = {}
    if isinstance(answer, dict) and answer.get("ok") is True:
        return True, ""
    said = answer.get("error") if isinstance(answer, dict) else None
    return False, said[:200] if isinstance(said, str) and " " in said.strip() else FAILED


# --- reflow bug ---------------------------------------------------------------

def ask_in_terminal() -> int:
    """`reflow bug`: the form's questions, one at a time. 0 sent, 1 not sent."""
    from reflow.tui.project import dropped_paths    # stdlib only; no Textual

    print(f"{TITLE}\n\nWhat went wrong? What did you do? What happened? What did you expect?\n"
          "End with an empty line.")
    text = ""
    try:
        lines = []
        while line := input("> "):
            lines.append(line)
        text = "\n".join(lines)
        if why := problem(text):
            print(f"{why} Nothing was sent.")
            return 1
        typed = input(f"Screenshots (optional): up to {SHOTS} files, dragged in or typed: ")
        shots = dropped_paths(typed)
        if typed.strip() and not shots:
            print("Can't open that, so no screenshot will be sent.")
        email = input("Email (optional), so we can write to you when it is fixed: ")
        size = os.get_terminal_size() if sys.stdout.isatty() else None
        also = details(size=f"{size.columns} x {size.lines}" if size else "")
        print(f"\nAlso sent:\n{also}" + (f"\n{len(shots)} screenshot(s)" if shots else "")
              + (f"\n{KEY_NOTE}" if _key() else ""))
        question = "\nSend Report? [y/N] "
        while input(question).strip().lower() in ("y", "yes"):
            print("Sending...")
            ok, why = send(text, email=email, screenshots=shots, also=also)
            if ok:
                print(THANKS)
                return 0
            print(why)
            question = "Try again? [y/N] "
    except (EOFError, KeyboardInterrupt):
        print()
    print("Nothing was sent." + (f" Your text, to copy:\n\n{text}" if text else ""))
    return 1


# --- the web pages ------------------------------------------------------------

def add_report_route(app) -> None:
    """GET and POST /publik-report, for `reflow learn` and `reflow watch`. The page sends its form
    here and this server passes it on, so the page never holds the key and its
    Content-Security-Policy still lets it talk to nothing but this server."""
    from fastapi import Request, Response
    from fastapi.concurrency import run_in_threadpool

    @app.get("/publik-report")
    def report_info() -> dict:
        return {"app": APP_NAME, "version": APP_VERSION, "os": _system(), "signed_in": _key() is not None}

    @app.post("/publik-report")
    async def report_bug(request: Request):
        def answer(status: int, body: bytes = b'{"ok": false}'):
            return Response(body, status, media_type="application/json")

        # Only reflow's own page may use it: not another site, nor one whose name points at this computer.
        if (request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
                or request.url.hostname not in ("127.0.0.1", "localhost")):
            return answer(403)
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > 5_000_000:
                return answer(413)
        return answer(200, await run_in_threadpool(forward, body, request.headers.get("content-type", "")))
