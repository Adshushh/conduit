#!/usr/bin/env python3
"""
Copy Conduit's handlers to the clipboard one by one, ready to paste into Cliq.

    python3 tools/paste.py            files changed since your last publish
    python3 tools/paste.py --all      all handlers
    python3 tools/paste.py 05 06      just these
    python3 tools/paste.py --list     show what changed, copy nothing

The three keys that never go into git are asked for once and kept in
.conduit-secrets (git-ignored, readable only by you). They are filled into the
copied text, never into the files in the repo.
"""
import getpass
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = os.path.join(ROOT, ".conduit-secrets")
PUBLISHED = os.path.join(ROOT, ".conduit-published")

HANDLERS = [
    ("01", "functions/01-function-conduitrepomenu.dg", "Function: conduitrepomenu"),
    ("02", "functions/02-function-conduitrepoadd.dg", "Function: conduitrepoadd"),
    ("03", "functions/03-function-conduitreporeindex.dg", "Function: conduitreporeindex"),
    ("04", "functions/04-function-conduitreporemove.dg", "Function: conduitreporemove"),
    ("05", "functions/05-function-conduitbugsubmit.dg", "Function: conduitbugsubmit"),
    ("06", "functions/06-function-conduitticketaction.dg", "Function: conduitticketaction"),
    ("07", "functions/07-function-conduitformsubmit.dg", "Function: conduitformsubmit"),
    ("08", "functions/08-function-conduitduplicate.dg", "Function: conduitduplicate"),
    ("09", "functions/09-function-conduitwidgetaction.dg", "Function: conduitwidgetaction"),
    ("10", "commands/10-command-repo.dg", "Command /repo: execution handler"),
    ("11", "commands/11-command-bug.dg", "Command /bug: execution handler"),
    ("12", "commands/12-command-link.dg", "Command /link: execution handler"),
    ("13", "message-actions/13-messageaction-reportasbug.dg", "Message action Report as bug"),
    ("14", "widgets/14-widget-desk-tabs.dg", "Widget Desk: tabs handler"),
    ("15", "widgets/15-widget-desk-view.dg", "Widget Desk: view handler"),
    ("17", "bot/17-bot-flux-messagehandler.dg", "Bot Flux: message handler"),
    ("18", "incoming-webhook/18-extension-incomingwebhook.dg", "Extension: incoming webhook handler"),
    ("19", "commands/19-command-sweep.dg", "Command /sweep: execution handler"),
    ("20", "functions/20-function-conduitsweepform.dg", "Function: conduitsweepform"),
    ("21", "functions/21-function-conduitsweepaction.dg", "Function: conduitsweepaction"),
    ("24", "functions/24-function-conduitstats.dg", "Function: conduitstats"),
]

WEBHOOK_PLACEHOLDER = "https://cliq.zoho.com/api/v2/applications/8855/incoming?appkey=PASTE_APP_KEY"
SECRET_PROMPTS = [
    ("webhook_url", "Marketplace incoming webhook URL (My Extensions -> Conduit -> Connectors)"),
    ("register_key", "CONDUIT_REGISTER_KEY (same value as on the indexer)"),
    ("app_key", "Marketplace app key for the Flux bot (not the sbx- one)"),
]


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_private_json(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_secrets():
    secrets = load_json(SECRETS)
    missing = [(k, p) for k, p in SECRET_PROMPTS if not secrets.get(k)]
    if missing:
        print("First run: Conduit needs three keys that are kept out of git.")
        print("They are saved in .conduit-secrets on this computer only.\n")
    for key, prompt in missing:
        while True:
            value = getpass.getpass(f"{prompt}: ").strip()
            if key == "webhook_url" and not (value.startswith("https://") and "/incoming?appkey=" in value):
                print("  That doesn't look like the incoming webhook URL. Try again.")
                continue
            if value.startswith("sbx-") and key == "app_key":
                print("  That's the sandbox key. Use the Marketplace one.")
                continue
            if value:
                break
        secrets[key] = value
    if missing:
        save_private_json(SECRETS, secrets)
        print()
    return secrets


def fill(text, secrets):
    text = text.replace(WEBHOOK_PLACEHOLDER, secrets["webhook_url"])
    text = text.replace("PASTE_REGISTER_KEY", secrets["register_key"])
    text = text.replace("PASTE_APP_KEY", secrets["app_key"])
    return text


def clipboard_command():
    override = os.environ.get("CONDUIT_CLIPBOARD_CMD")
    if override:
        return override.split()
    if sys.platform == "win32":
        return ["windows"]
    candidates = [
        (["wl-copy"], os.environ.get("WAYLAND_DISPLAY")),
        (["xclip", "-selection", "clipboard"], True),
        (["xsel", "--clipboard", "--input"], True),
        (["pbcopy"], True),
        (["clip.exe"], True),
        (["clip"], sys.platform == "win32"),
    ]
    for cmd, usable in candidates:
        if usable and shutil.which(cmd[0]):
            return cmd
    return None


def copy_windows(text):
    """Put text on the Windows clipboard as Unicode, so arrows, dots and emojis survive."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le") + b"\x00\x00"
    handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
    pointer = kernel32.GlobalLock(handle)
    ctypes.memmove(pointer, data, len(data))
    kernel32.GlobalUnlock(handle)
    for _ in range(20):  # another program may be holding the clipboard for a moment
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise OSError("the clipboard is busy; try again")
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(13, handle):  # CF_UNICODETEXT
            raise OSError("could not set the clipboard")
    finally:
        user32.CloseClipboard()


def copy(text, cmd):
    if cmd == ["windows"]:
        copy_windows(text)
        return
    if os.path.basename(cmd[0]).lower() in ("clip.exe", "clip"):
        # clip.exe reads UTF-16 with a byte-order mark; plain UTF-8 turns arrows and emojis into junk
        data = b"\xff\xfe" + text.encode("utf-16-le")
    else:
        data = text.encode("utf-8")
    subprocess.run(cmd, input=data, check=True)


def ask(prompt):
    try:
        return input(prompt)
    except EOFError:
        return ""


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    flags = {a for a in argv if a.startswith("--")}
    if "--help" in flags or "-h" in argv:
        print(__doc__)
        return 0
    published = load_json(PUBLISHED)

    chosen = []
    for num, rel, component in HANDLERS:
        path = os.path.join(ROOT, "handlers", rel)
        source = read(path)
        changed = published.get(num) != digest(source)
        if args:
            if num in args or num.lstrip("0") in args:
                chosen.append((num, rel, component, source))
        elif "--all" in flags or changed:
            chosen.append((num, rel, component, source))

    if not chosen:
        print("Nothing changed since your last publish. Use --all to copy everything anyway.")
        return 0
    if "--list" in flags:
        print(f"{len(chosen)} handler(s) to paste:")
        for num, rel, component, _ in chosen:
            print(f"  {num}  {component:40}  handlers/{rel}")
        return 0

    cmd = clipboard_command()
    if not cmd:
        print("No clipboard tool found. On Ubuntu: sudo apt install xclip  (or wl-clipboard on Wayland)")
        return 1
    secrets = get_secrets()

    print(f"{len(chosen)} handler(s) to paste. In Cliq: open the component, Ctrl+A, Ctrl+V, Save.\n")
    done = []
    for i, (num, rel, component, source) in enumerate(chosen, 1):
        text = fill(source, secrets)
        if "PASTE_APP_KEY" in text or "PASTE_REGISTER_KEY" in text:
            print(f"  {num}: a placeholder is still empty, check .conduit-secrets. Skipped.")
            continue
        copy(text, cmd)
        print(f"[{i}/{len(chosen)}] {component}")
        print(f"        handlers/{rel}  ({len(text.splitlines())} lines)  copied")
        answer = ask("        Paste and save in Cliq, then press Enter (s = skip, q = quit): ").strip().lower()
        if answer == "q":
            break
        if answer != "s":
            done.append((num, source))
    copy("", cmd)          # don't leave a key sitting on the clipboard

    if not done:
        print("\nNothing marked as pasted.")
        return 0
    print(f"\n{len(done)} pasted. Now click Publish in Cliq.")
    if ask("Published? Press y to remember these as published, anything else to skip: ").strip().lower() == "y":
        for num, source in done:
            published[num] = digest(source)
        save_private_json(PUBLISHED, published)
        print("Saved. Next time only files changed after this will be offered.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
