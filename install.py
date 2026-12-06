#!/usr/bin/env python3
"""Choose, install, or remove a Firefox theme. Requires Python 3.11+."""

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

ROOT = Path(__file__).resolve().parent
STYLESHEETS = {
    "userContent.css": ("fx-theme-content.css", "arc-dark-firefox.css", b"/* Arc Dark for Firefox's built-in pages."),
    "userChrome.css": ("fx-theme-chrome.css", "arc-dark-firefox-chrome.css", b"/* Arc Dark for the Firefox toolbar"),
}
PALETTE_SLOT = b"    /* THEME_PALETTE */"
EXPORT_HEADER = b"/* Firefox Theme Installer: exported theme "
OWNER = b"/* firefox-theme-installer: managed by install.py */\n"
LEGACY_OWNER = b"/* arc-dark-firefox: managed by install.py */"
PREF = "toolkit.legacyUserProfileCustomizations.stylesheets"
CSS_START = b"/* BEGIN firefox-theme-installer */"
CSS_END = b"/* END firefox-theme-installer */"
JS_START = b"// BEGIN firefox-theme-installer"
JS_END = b"// END firefox-theme-installer"
NO_EOF_NEWLINE = b" (restore missing final newline)"
CHARSET = re.compile(rb'@charset "[^"\r\n]+";(?:\r?\n)?', re.IGNORECASE)
FIND_PROFILE = "Open about:support in Firefox and use --profile with the Profile Folder path."


def discover_themes() -> dict[str, Path]:
    return {
        path.name: path / "palette.css"
        for path in sorted((ROOT / "themes").iterdir())
        if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", path.name) and (path / "palette.css").is_file()
    }


def print_themes(themes: dict[str, Path], *, numbered: bool = False) -> None:
    for index, name in enumerate(themes, 1):
        print(f"  {index}. {name}" if numbered else name)


def choose_theme(themes: dict[str, Path]) -> str:
    if not sys.stdin.isatty():
        raise ValueError("Specify a theme ID, for example: install.py install arc-dark. See the themes command.")
    print("Available themes:")
    print_themes(themes, numbered=True)
    while True:
        answer = input("Choose a theme by number or ID (Enter to cancel): ").strip()
        if not answer:
            raise EOFError
        if answer in themes:
            return answer
        if re.fullmatch(r"[0-9]{1,6}", answer) and 1 <= int(answer) <= len(themes):
            return list(themes)[int(answer) - 1]
        print("Unknown theme. Choose one of the listed IDs or numbers.")


def render_theme(theme: str, themes: dict[str, Path]) -> dict[str, bytes]:
    if theme not in themes:
        raise ValueError(f"Unknown theme {theme!r}. See the themes command.")
    palette = themes[theme].read_bytes().strip()
    if not palette:
        raise ValueError(f"Empty palette for {theme}.")
    palette = b"\n".join(b"    " + line for line in palette.splitlines())
    header = EXPORT_HEADER + theme.encode("ascii") + b" */\n"
    styles = {}
    for entry in STYLESHEETS:
        template = (ROOT / "shared" / entry).read_bytes()
        if template.count(PALETTE_SLOT) != 1:
            raise ValueError(f"Expected one palette slot in shared/{entry}.")
        styles[entry] = header + template.replace(PALETTE_SLOT, palette)
    return styles


def export_theme(styles: dict[str, bytes], output: Path) -> None:
    for entry in styles:
        target = output / entry
        if target.exists() or target.is_symlink():
            raise ValueError(f"Won't overwrite {target}. Choose an empty output folder.")
    output.mkdir(parents=True, exist_ok=True)
    for entry, css in styles.items():
        with (output / entry).open("xb") as stream:
            stream.write(css)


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
        raise ValueError(f"Incomplete or duplicate theme block near {start.decode()!r}.")
    before, after = data[:match.start()], data[match.end():]
    if start.startswith(b"//") and match[1] and not after:
        before = before[:-2] if before.endswith(b"\r\n") else before.removesuffix(b"\n")
    return before + after


def strip_managed(content: bytes, start: bytes, end: bytes) -> bytes:
    content = remove_block(content, start, end)
    return remove_block(content, start.replace(b"firefox-theme-installer", b"arc-dark-firefox"),
                        end.replace(b"firefox-theme-installer", b"arc-dark-firefox"))


def update_file(data: bytes, *, install: bool, stylesheet: str | None = None) -> bytes:
    prefix, content = split_preamble(data, stylesheet is not None)
    start, end = (CSS_START, CSS_END) if stylesheet is not None else (JS_START, JS_END)
    content = strip_managed(content, start, end)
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


def change_profile(profile: Path, styles: dict[str, bytes] | None) -> None:
    if not (profile / "prefs.js").is_file():
        raise ValueError(f"Not an initialized Firefox profile: {profile}. {FIND_PROFILE}")
    chrome = profile / "chrome"
    if chrome.is_symlink():
        raise ValueError(f"Refusing to edit a symbolic link: {chrome}. Use manual installation.")
    install = styles is not None
    configs, payloads, obsolete = [], [], []
    for entry, (stylesheet, legacy_name, legacy_marker) in STYLESHEETS.items():
        css_path, theme_path, legacy_path = chrome / entry, chrome / stylesheet, chrome / legacy_name
        css, theme = map(read_file, (css_path, theme_path))
        if theme_path.exists() and not theme.startswith(OWNER):
            raise ValueError(f"Not managed by this installer: {theme_path}. Move it before continuing.")
        # Only retire files written by the previous installer, never a manual copy.
        legacy = read_file(legacy_path) if legacy_path.is_file() and not legacy_path.is_symlink() else b""
        retire_legacy = legacy.startswith(LEGACY_OWNER)
        unmanaged = strip_managed(split_preamble(css, True)[1], CSS_START, CSS_END)
        old_import, new_import = legacy_name.encode() in unmanaged, stylesheet.encode() in unmanaged
        if install and (old_import or new_import or legacy_marker in unmanaged or EXPORT_HEADER in unmanaged):
            raise ValueError(f"An unmanaged theme copy is already in {entry}. Remove only its rules or import first.")
        if (retire_legacy and old_import) or (theme and new_import):
            raise ValueError(f"{entry} refers to a managed file outside the installer block. Remove that import first.")
        configs.append((css_path, css, update_file(css, install=install, stylesheet=stylesheet)))
        payloads.append((theme_path, theme, OWNER + styles[entry] if styles is not None else b""))
        if retire_legacy:
            obsolete.append((legacy_path, legacy, b""))
    js_path = profile / "user.js"
    js = read_file(js_path)
    configs.append((js_path, js, update_file(js, install=install)))

    # Preflight all files first, then write payloads before adding imports.
    for change in (payloads + configs if install else configs + payloads) + obsolete:
        write_file(*change)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("install", "uninstall", "list", "themes", "export"), default="install")
    parser.add_argument("theme", nargs="?", help="theme ID for install or export; run themes to list IDs")
    parser.add_argument("--profile", type=Path, help="path to the Firefox Profile Folder (not its parent)")
    parser.add_argument("--output", type=Path, help="output directory for export")
    args = parser.parse_args()
    if args.theme and args.action not in {"install", "export"}:
        parser.error(f"{args.action} does not take a theme ID")
    if args.profile is not None and args.action in {"list", "themes", "export"}:
        parser.error(f"{args.action} does not take --profile")
    if args.action == "export" and (args.theme is None or args.output is None):
        parser.error("export requires a theme ID and --output")
    if args.output is not None and args.action != "export":
        parser.error("--output is only for export")
    try:
        styles = theme = None
        if args.action in {"themes", "install", "export"}:
            themes = discover_themes()
            if not themes:
                raise ValueError("No theme palettes found.")
            if args.action == "themes":
                print_themes(themes)
                return 0
            theme = args.theme or choose_theme(themes)
            styles = render_theme(theme, themes)
            if args.action == "export":
                output = args.output.expanduser()
                export_theme(styles, output)
                print(f"Exported {theme} to {output}.")
                return 0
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
        change_profile(profile, styles)
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.", file=sys.stderr)
        return 130
    except (OSError, ValueError, configparser.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if args.action == "install":
        print(f"Theme {theme} installed in {profile}. Start Firefox to apply it.")
    else:
        print(f"Managed theme files removed from {profile}. Start Firefox to apply the change.")
        print(f"Reset {PREF} in about:config only if you do not use other custom styles.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
