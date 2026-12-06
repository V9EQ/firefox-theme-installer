#!/usr/bin/env python3
"""Install or remove Arc Dark in a Firefox profile. Requires Python 3.11+."""

from __future__ import annotations

import argparse
import codecs
import configparser
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

STYLESHEETS = {
    "userContent.css": ("arc-dark-firefox.css", b"/* Arc Dark for Firefox's built-in pages."),
    "userChrome.css": ("arc-dark-firefox-chrome.css", b"/* Arc Dark for the Firefox toolbar"),
}
OWNER = b"/* arc-dark-firefox: managed by install.py */\n"
PREF = "toolkit.legacyUserProfileCustomizations.stylesheets"
CSS_START = b"/* BEGIN arc-dark-firefox */"
CSS_END = b"/* END arc-dark-firefox */"
JS_START = b"// BEGIN arc-dark-firefox"
JS_END = b"// END arc-dark-firefox"
NO_EOF_NEWLINE = b" (restore missing final newline)"
CHARSET = re.compile(rb'@charset "[^"\r\n]+";(?:\r?\n)?', re.IGNORECASE)
FIND_PROFILE = "Open about:support in Firefox and use --profile with the Profile Folder path."


def profile_roots(home: Path, env, platform: str) -> list[Path]:
    if platform == "win32":
        roaming = Path(env.get("APPDATA") or home / "AppData/Roaming")
        packages = Path(env.get("LOCALAPPDATA") or home / "AppData/Local") / "Packages"
        return [roaming / "Mozilla/Firefox", *(
            package / "LocalCache/Roaming/Mozilla/Firefox"
            for package in sorted(packages.glob("Mozilla.Firefox*_*"))
        )]
    if platform.startswith("linux"):
        xdg = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
        if not xdg.is_absolute():
            xdg = home / ".config"
        flatpak = home / ".var/app/org.mozilla.firefox"
        snap = home / "snap/firefox/common"
        return [xdg / "mozilla/firefox", home / ".mozilla/firefox",
                flatpak / "config/mozilla/firefox", flatpak / ".mozilla/firefox",
                snap / ".mozilla/firefox", snap / ".config/mozilla/firefox"]
    return []


def discover_profiles(roots: list[Path]) -> dict[Path, str]:
    profiles = {}
    for root in roots:
        index = root / "profiles.ini"
        if not index.is_file():
            continue
        config = configparser.ConfigParser(interpolation=None)
        with index.open(encoding="utf-8-sig") as stream:
            config.read_file(stream)
        for name in config.sections():
            entry = config[name]
            if not re.fullmatch(r"Profile\d+", name) or not entry.get("Path"):
                continue
            path = Path(entry["Path"])
            if entry.get("IsRelative") == "1":
                path = root / path
            if path.is_absolute() and (path / "prefs.js").is_file():
                path = path.resolve()
                profiles.setdefault(path, entry.get("Name", path.name))
    return profiles


def read_file(path: Path) -> bytes:
    if path.is_symlink():
        raise ValueError(f"Refusing to edit a symbolic link: {path}. Use manual installation.")
    if path.exists() and not path.is_file():
        raise ValueError(f"Not a regular file: {path}")
    return path.read_bytes() if path.is_file() else b""


def split_preamble(data: bytes, css: bool = False) -> tuple[bytes, bytes]:
    """Keep any UTF-8 BOM and CSS @charset ahead of the managed block."""
    offset = len(codecs.BOM_UTF8) if data.startswith(codecs.BOM_UTF8) else 0
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) or b"\x00" in data:
        raise ValueError("Cannot safely edit a UTF-16 or binary configuration file.")
    if css and (match := CHARSET.match(data, offset)):
        offset = match.end()
    return data[:offset], data[offset:]


def remove_block(data: bytes, start: bytes, end: bytes) -> bytes:
    # A malformed or duplicated marker is safer to handle manually than to guess at.
    if start not in data and end not in data:
        return data
    pattern = (rb"(?m)^" + re.escape(start) + rb"(" + re.escape(NO_EOF_NEWLINE) + rb")?\r?\n"
               + rb"[^\r\n]+\r?\n" + re.escape(end) + rb"(?:\r?\n|\Z)")
    match = re.search(pattern, data)
    if not match or data.count(start) != 1 or data.count(end) != 1:
        raise ValueError(f"Incomplete or duplicate Arc Dark block near {start.decode()!r}.")
    before, after = data[:match.start()], data[match.end():]
    if start == JS_START and match[1] and not after:
        before = before[:-2] if before.endswith(b"\r\n") else before.removesuffix(b"\n")
    return before + after


def update_file(data: bytes, *, install: bool, stylesheet: str | None = None) -> bytes:
    prefix, content = split_preamble(data, stylesheet is not None)
    start, end = (CSS_START, CSS_END) if stylesheet is not None else (JS_START, JS_END)
    content = remove_block(content, start, end)
    if not install:
        return prefix + content
    newline = b"\r\n" if b"\r\n" in data else b"\n"
    if stylesheet is not None:
        return prefix + newline.join((start, f'@import url("{stylesheet}");'.encode(), end, b"")) + content
    preference = f'user_pref("{PREF}", true);'.encode()
    separator = newline if content and not content.endswith(b"\n") else b""
    marker = start + (NO_EOF_NEWLINE if separator else b"")
    return prefix + content + separator + newline.join((marker, preference, end, b""))


def write_file(path: Path, old: bytes, new: bytes) -> None:
    if old == new:
        return
    if not new:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_bytes(new)
        if path.exists() and os.name == "posix":
            temp.chmod(stat.S_IMODE(path.stat().st_mode))
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def change_profile(profile: Path, *, install: bool) -> None:
    if not (profile / "prefs.js").is_file():
        raise ValueError(f"Not an initialized Firefox profile: {profile}. {FIND_PROFILE}")
    chrome = profile / "chrome"
    if chrome.is_symlink():
        raise ValueError(f"Refusing to edit a symbolic link: {chrome}. Use manual installation.")
    configs, payloads = [], []
    for entry, (stylesheet, manual_marker) in STYLESHEETS.items():
        css_path, theme_path = chrome / entry, chrome / stylesheet
        css, theme = map(read_file, (css_path, theme_path))
        if theme_path.exists() and not theme.startswith(OWNER):
            raise ValueError(f"Not managed by this installer: {theme_path}. Move it before continuing.")
        if install:
            unmanaged_css = remove_block(split_preamble(css, True)[1], CSS_START, CSS_END)
            if manual_marker in unmanaged_css or stylesheet.encode() in unmanaged_css:
                raise ValueError(f"An unmanaged copy of Arc Dark is already in {entry}. "
                                 "Remove only its rules or import first.")
        new_css = update_file(css, install=install, stylesheet=stylesheet)
        new_theme = OWNER + Path(__file__).with_name(entry).read_bytes() if install else b""
        configs.append((css_path, css, new_css))
        payloads.append((theme_path, theme, new_theme))
    js_path = profile / "user.js"
    js = read_file(js_path)
    configs.append((js_path, js, update_file(js, install=install)))

    # Preflight both entry points before changing any files. Write payloads before
    # adding imports, or remove imports first on uninstall.
    for change in (payloads + configs if install else configs + payloads):
        write_file(*change)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("install", "uninstall", "list"), default="install")
    parser.add_argument("--profile", type=Path, help="path to the Firefox Profile Folder (not its parent)")
    args = parser.parse_args()
    if args.profile is not None and args.action == "list":
        parser.error("list does not take --profile")
    try:
        if args.profile is not None:
            profile = args.profile.expanduser().resolve(strict=True)
        else:
            profiles = discover_profiles(profile_roots(Path.home(), os.environ, sys.platform))
            if not profiles:
                raise ValueError(f"No initialized Firefox profiles found. {FIND_PROFILE}")
            if args.action == "list" or len(profiles) > 1:
                for path, name in profiles.items():
                    print(f"{name}: {path}")
                if args.action == "list":
                    return 0
                raise ValueError(f"Multiple profiles found; no files changed. {FIND_PROFILE}")
            profile = next(iter(profiles))
        change_profile(profile, install=args.action == "install")
    except (OSError, ValueError, configparser.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.action == "install":
        print(f"Arc Dark installed in {profile}. Start Firefox to apply it.")
    else:
        print(f"Managed Arc Dark files removed from {profile}. Start Firefox to apply the change.")
        print(f"Reset {PREF} in about:config only if you do not use other custom styles.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
