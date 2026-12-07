import codecs
import contextlib
from io import StringIO
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import install


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.profile = self.root / "a profile"
        self.profile.mkdir()
        self.prefs = self.profile / "prefs.js"
        self.prefs.write_bytes(b'// Existing Firefox preferences\n')
        self.chrome = self.profile / "chrome"
        self.css = self.chrome / "userContent.css"
        self.toolbar = self.chrome / "userChrome.css"
        self.js = self.profile / "user.js"
        self.theme = self.chrome / "fx-theme-content.css"
        self.toolbar_theme = self.chrome / "fx-theme-chrome.css"
        self.themes = install.discover_themes()
        self.arc_dark = install.render_theme("arc-dark", self.themes)

    def test_cli_install_and_uninstall(self):
        def run(*args):
            return subprocess.run(
                [sys.executable, str(Path(install.__file__)), *args, "--profile", str(self.profile)],
                capture_output=True, text=True, check=True,
            )

        self.assertIn("installed", run("install", "arc-dark").stdout)
        for entry, (payload, _, _) in install.STYLESHEETS.items():
            with self.subTest(entry=entry):
                self.assertEqual((self.chrome / payload).read_bytes(), install.OWNER + self.arc_dark[entry])
                self.assertIn(f'@import url("{payload}");'.encode(), (self.chrome / entry).read_bytes())
        self.assertIn(f'user_pref("{install.PREF}", true);'.encode(), self.js.read_bytes())
        self.assertIn("removed", run("uninstall").stdout)
        self.assertFalse(self.theme.exists())
        self.assertFalse(self.toolbar_theme.exists())
        self.assertFalse(self.css.exists())
        self.assertFalse(self.toolbar.exists())
        self.assertFalse(self.js.exists())
        self.assertEqual(self.prefs.read_bytes(), b'// Existing Firefox preferences\n')
        run("uninstall")

    def test_roundtrip_preserves_existing_styling_and_preferences(self):
        self.chrome.mkdir()
        original_css = codecs.BOM_UTF8 + b'@charset "UTF-8";\r\n@namespace url("http://www.w3.org/1999/xhtml");\r\nbody {}'
        original_js = codecs.BOM_UTF8 + f'user_pref("{install.PREF}", false);\r\n// No final newline'.encode()
        original_toolbar = b'@namespace url("http://www.mozilla.org/keymaster/gatekeeper/there.is.only.xul");\n'
        self.css.write_bytes(original_css)
        self.toolbar.write_bytes(original_toolbar)
        self.js.write_bytes(original_js)
        install.change_profile(self.profile, self.arc_dark)
        enabled_css, enabled_js = self.css.read_bytes(), self.js.read_bytes()
        enabled_toolbar = self.toolbar.read_bytes()
        install.change_profile(self.profile, self.arc_dark)
        self.assertEqual(self.css.read_bytes(), enabled_css)
        self.assertEqual(self.toolbar.read_bytes(), enabled_toolbar)
        self.assertEqual(self.js.read_bytes(), enabled_js)
        self.assertTrue(enabled_css.startswith(codecs.BOM_UTF8 + b'@charset "UTF-8";\r\n' + install.CSS_START))
        self.assertLess(enabled_css.index(b"@import"), enabled_css.index(b"@namespace"))
        self.assertTrue(enabled_js.startswith(original_js + b"\r\n"))
        self.assertLess(enabled_js.index(b"false"), enabled_js.index(b"true"))
        install.change_profile(self.profile, None)
        self.assertEqual(self.css.read_bytes(), original_css)
        self.assertEqual(self.toolbar.read_bytes(), original_toolbar)
        self.assertEqual(self.js.read_bytes(), original_js)

    def test_upgrades_an_existing_content_only_install(self):
        self.chrome.mkdir()
        legacy = self.chrome / "arc-dark-firefox.css"
        legacy.write_bytes(install.LEGACY_OWNER + b"\n/* v1 content */\n")
        self.css.write_bytes(b'/* BEGIN arc-dark-firefox */\n@import url("arc-dark-firefox.css");\n'
                             b'/* END arc-dark-firefox */\n/* my rules */\n')
        self.js.write_bytes(install.update_file(b"// my prefs", install=True)
                            .replace(b"firefox-theme-installer", b"arc-dark-firefox"))
        install.change_profile(self.profile, self.arc_dark)
        self.assertEqual(self.css.read_bytes().count(install.CSS_START), 1)
        self.assertNotIn(b"@import url(\"arc-dark-firefox.css\")", self.css.read_bytes())
        self.assertFalse(legacy.exists())
        self.assertTrue(self.toolbar_theme.exists())
        self.assertEqual(self.js.read_bytes().count(install.JS_START), 1)
        self.assertNotIn(b"arc-dark-firefox", self.js.read_bytes())
        install.change_profile(self.profile, None)
        self.assertEqual(self.js.read_bytes(), b"// my prefs")
        self.assertEqual(self.css.read_bytes(), b"/* my rules */\n")
        self.assertFalse(self.toolbar.exists())
        self.assertFalse(self.toolbar_theme.exists())

    def test_switches_theme_without_adding_css_imports(self):
        install.change_profile(self.profile, self.arc_dark)
        entry_points = self.css.read_bytes(), self.toolbar.read_bytes(), self.js.read_bytes()
        for theme in ("absolutely", "absolutely-light", "arc-dark"):
            with self.subTest(theme=theme):
                styles = install.render_theme(theme, self.themes)
                install.change_profile(self.profile, styles)
                self.assertEqual((self.css.read_bytes(), self.toolbar.read_bytes(), self.js.read_bytes()), entry_points)
                self.assertEqual(self.theme.read_bytes(), install.OWNER + styles["userContent.css"])
                self.assertEqual(self.toolbar_theme.read_bytes(), install.OWNER + styles["userChrome.css"])

    def test_export_is_standalone_and_never_overwrites(self):
        output = self.root / "export"
        install.export_theme(self.arc_dark, output)
        for entry, css in self.arc_dark.items():
            self.assertEqual((output / entry).read_bytes(), css)
            self.assertIn(b"--fx-scheme: dark", css)
            self.assertNotIn(install.PALETTE_SLOT, css)
            self.assertNotIn(b"@import", css)
        with self.assertRaisesRegex(ValueError, "Won't overwrite"):
            install.export_theme(install.render_theme("absolutely", self.themes), output)
        self.assertEqual((output / "userChrome.css").read_bytes(), self.arc_dark["userChrome.css"])

    def test_catalog_palettes_cover_every_shared_token(self):
        bundled = {"absolutely", "absolutely-light", "arc-dark", "ayu", "catppuccin", "catppuccin-light",
                   "dracula", "github-dark", "github-light", "lobster", "nord", "notion", "notion-light"}
        self.assertLessEqual(bundled, self.themes.keys())
        for theme in self.themes:
            for entry, css in install.render_theme(theme, self.themes).items():
                with self.subTest(theme=theme, entry=entry):
                    declared = set(re.findall(rb"(--fx-[a-z-]+):", css))
                    used = set(re.findall(rb"var\((--fx-[a-z-]+)\)", css))
                    self.assertLessEqual(used, declared)

    def test_palette_text_contrast(self):
        def luminance(hex_color):
            channels = (int(hex_color[i:i + 2], 16) / 255 for i in (0, 2, 4))
            linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
            return sum(channel * weight for channel, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

        pairs = [("text", "canvas"), ("text", "panel"), ("muted", "panel"), ("link", "panel"),
                 ("on-accent", "accent"), ("on-accent", "accent-hover"), ("on-accent", "accent-active")]
        for theme, path in self.themes.items():
            palette = dict(re.findall(r"--fx-([a-z-]+): #([0-9a-fA-F]{6});", path.read_text(encoding="utf-8")))
            for text, surface in pairs:
                with self.subTest(theme=theme, text=text, surface=surface):
                    low, high = sorted((luminance(palette[text]), luminance(palette[surface])))
                    self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5)

    def test_unknown_theme_does_not_modify_profile(self):
        with (patch.object(sys, "argv", ["install.py", "install", "../shared", "--profile", str(self.profile)]),
              contextlib.redirect_stderr(StringIO()) as error):
            self.assertEqual(install.main(), 1)
        self.assertIn("Unknown theme", error.getvalue())
        self.assertFalse(self.chrome.exists())

    def test_theme_prompt_accepts_number_or_id(self):
        with (patch.object(sys.stdin, "isatty", return_value=True),
              patch("builtins.input", side_effect=["missing", "1"]),
              contextlib.redirect_stdout(StringIO())):
            self.assertEqual(install.choose_theme(self.themes), next(iter(self.themes)))
        with (patch.object(sys.stdin, "isatty", return_value=True),
              patch("builtins.input", return_value="arc-dark"),
              contextlib.redirect_stdout(StringIO())):
            self.assertEqual(install.choose_theme(self.themes), "arc-dark")

    def test_preserves_rules_added_after_install(self):
        install.change_profile(self.profile, self.arc_dark)
        custom_css = b":root { color: red; }\n"
        custom_js = b'user_pref("browser.startup.page", 1);\n'
        self.css.write_bytes(self.css.read_bytes() + custom_css)
        self.js.write_bytes(self.js.read_bytes() + custom_js)
        install.change_profile(self.profile, None)
        self.assertEqual(self.css.read_bytes(), custom_css)
        self.assertEqual(self.js.read_bytes(), custom_js)

    def test_refuses_manual_copy_and_unmanaged_stylesheet(self):
        self.chrome.mkdir()
        self.css.write_bytes(self.arc_dark["userContent.css"])
        with self.assertRaisesRegex(ValueError, "unmanaged theme copy"):
            install.change_profile(self.profile, self.arc_dark)
        self.assertFalse(self.js.exists())
        self.assertFalse(self.theme.exists())
        self.theme.write_bytes(b"/* Personal rules */\n")
        with self.assertRaisesRegex(ValueError, "Not managed"):
            install.change_profile(self.profile, None)
        self.assertEqual(self.theme.read_bytes(), b"/* Personal rules */\n")

    def test_refuses_unmanaged_toolbar_before_writing(self):
        self.chrome.mkdir()
        self.toolbar_theme.write_bytes(b"/* Foreign stylesheet */\n")
        with self.assertRaisesRegex(ValueError, "Not managed"):
            install.change_profile(self.profile, self.arc_dark)
        self.assertFalse(self.theme.exists())
        self.assertFalse(self.css.exists())
        self.assertFalse(self.js.exists())
        self.assertEqual(self.toolbar_theme.read_bytes(), b"/* Foreign stylesheet */\n")

    def test_refuses_incomplete_block_before_writing(self):
        self.js.write_bytes(b"// BEGIN arc-dark-firefox\n")
        with self.assertRaisesRegex(ValueError, "Incomplete or duplicate"):
            install.change_profile(self.profile, self.arc_dark)
        self.assertFalse(self.chrome.exists())

    @unittest.skipUnless(os.name == "posix", "POSIX file modes")
    def test_preserves_existing_config_mode(self):
        self.js.write_bytes(b"// local settings\n")
        self.js.chmod(0o640)
        install.change_profile(self.profile, self.arc_dark)
        self.assertEqual(self.js.stat().st_mode & 0o777, 0o640)

    def test_discovers_relative_and_absolute_profiles(self):
        external = self.root / "other profile"
        external.mkdir()
        (external / "prefs.js").touch()
        index = self.root / "profiles.ini"
        index.write_text(f"""[Profile0]
Name=Personal 100%
IsRelative=1
Path={self.profile.name}
[Profile1]
Name=Work
IsRelative=0
Path={external}
[Profile2]
Name=Missing
IsRelative=1
Path=not-there
[Install001]
Default={self.profile.name}
""", encoding="utf-8-sig")
        self.assertEqual(install.discover_profiles([self.root, self.root]),
                         {self.profile: "Personal 100%", external: "Work"})

    def test_ambiguous_selection_is_read_only(self):
        with (patch.object(sys, "argv", ["install.py", "install", "arc-dark"]),
              patch.object(install, "discover_profiles", return_value={self.profile: "One", self.root: "Two"}),
              contextlib.redirect_stdout(StringIO()) as output,
              contextlib.redirect_stderr(StringIO()) as error):
            self.assertEqual(install.main(), 1)
        self.assertIn("One:", output.getvalue())
        self.assertIn("Multiple profiles", error.getvalue())
        self.assertFalse(self.chrome.exists())

    def test_search_roots_include_platform_package_locations(self):
        home, xdg = self.root, self.root / "xdg"
        roots = install.profile_roots(home, {"XDG_CONFIG_HOME": str(xdg)}, "linux")
        self.assertIn(xdg / "mozilla/firefox", roots)
        self.assertIn(home / ".var/app/org.mozilla.firefox/config/mozilla/firefox", roots)
        self.assertIn(home / "snap/firefox/common/.mozilla/firefox", roots)
        relative_xdg = install.profile_roots(home, {"XDG_CONFIG_HOME": "relative"}, "linux")
        self.assertIn(home / ".config/mozilla/firefox", relative_xdg)
        local, roaming = home / "local", home / "roaming"
        msix = local / "Packages/Mozilla.Firefox_example"
        msix.mkdir(parents=True)
        roots = install.profile_roots(home, {"APPDATA": str(roaming), "LOCALAPPDATA": str(local)}, "win32")
        self.assertIn(roaming / "Mozilla/Firefox", roots)
        self.assertIn(msix / "LocalCache/Roaming/Mozilla/Firefox", roots)


if __name__ == "__main__":
    unittest.main()
