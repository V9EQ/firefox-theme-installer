import codecs
import contextlib
from io import StringIO
import os
from pathlib import Path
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
        self.theme = self.chrome / "arc-dark-firefox.css"
        self.toolbar_theme = self.chrome / "arc-dark-firefox-chrome.css"

    def test_cli_install_and_uninstall(self):
        def run(action):
            return subprocess.run(
                [sys.executable, str(Path(install.__file__)), action, "--profile", str(self.profile)],
                capture_output=True, text=True, check=True,
            )

        self.assertIn("installed", run("install").stdout)
        for entry, (payload, _) in install.STYLESHEETS.items():
            with self.subTest(entry=entry):
                source = Path(install.__file__).with_name(entry).read_bytes()
                self.assertEqual((self.chrome / payload).read_bytes(), install.OWNER + source)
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
        install.change_profile(self.profile, install=True)
        enabled_css, enabled_js = self.css.read_bytes(), self.js.read_bytes()
        enabled_toolbar = self.toolbar.read_bytes()
        install.change_profile(self.profile, install=True)
        self.assertEqual(self.css.read_bytes(), enabled_css)
        self.assertEqual(self.toolbar.read_bytes(), enabled_toolbar)
        self.assertEqual(self.js.read_bytes(), enabled_js)
        self.assertTrue(enabled_css.startswith(codecs.BOM_UTF8 + b'@charset "UTF-8";\r\n' + install.CSS_START))
        self.assertLess(enabled_css.index(b"@import"), enabled_css.index(b"@namespace"))
        self.assertTrue(enabled_js.startswith(original_js + b"\r\n"))
        self.assertLess(enabled_js.index(b"false"), enabled_js.index(b"true"))
        install.change_profile(self.profile, install=False)
        self.assertEqual(self.css.read_bytes(), original_css)
        self.assertEqual(self.toolbar.read_bytes(), original_toolbar)
        self.assertEqual(self.js.read_bytes(), original_js)

    def test_upgrades_an_existing_content_only_install(self):
        self.chrome.mkdir()
        self.theme.write_bytes(install.OWNER + b"/* v1 content */\n")
        self.css.write_bytes(b'/* BEGIN arc-dark-firefox */\n@import url("arc-dark-firefox.css");\n'
                             b'/* END arc-dark-firefox */\n/* my rules */\n')
        self.js.write_bytes(install.update_file(b"", install=True))
        install.change_profile(self.profile, install=True)
        self.assertEqual(self.css.read_bytes().count(install.CSS_START), 1)
        self.assertNotIn(b"v1 content", self.theme.read_bytes())
        self.assertTrue(self.toolbar_theme.exists())
        self.assertEqual(self.js.read_bytes().count(install.JS_START), 1)
        install.change_profile(self.profile, install=False)
        self.assertEqual(self.css.read_bytes(), b"/* my rules */\n")
        self.assertFalse(self.toolbar.exists())
        self.assertFalse(self.toolbar_theme.exists())

    def test_preserves_rules_added_after_install(self):
        install.change_profile(self.profile, install=True)
        custom_css = b":root { color: red; }\n"
        custom_js = b'user_pref("browser.startup.page", 1);\n'
        self.css.write_bytes(self.css.read_bytes() + custom_css)
        self.js.write_bytes(self.js.read_bytes() + custom_js)
        install.change_profile(self.profile, install=False)
        self.assertEqual(self.css.read_bytes(), custom_css)
        self.assertEqual(self.js.read_bytes(), custom_js)

    def test_refuses_manual_copy_and_unmanaged_stylesheet(self):
        self.chrome.mkdir()
        self.css.write_bytes(Path(install.__file__).with_name("userContent.css").read_bytes())
        with self.assertRaisesRegex(ValueError, "unmanaged copy"):
            install.change_profile(self.profile, install=True)
        self.assertFalse(self.js.exists())
        self.assertFalse(self.theme.exists())
        self.theme.write_bytes(b"/* Personal rules */\n")
        with self.assertRaisesRegex(ValueError, "Not managed"):
            install.change_profile(self.profile, install=False)
        self.assertEqual(self.theme.read_bytes(), b"/* Personal rules */\n")

    def test_refuses_unmanaged_toolbar_before_writing(self):
        self.chrome.mkdir()
        self.toolbar_theme.write_bytes(b"/* Foreign stylesheet */\n")
        with self.assertRaisesRegex(ValueError, "Not managed"):
            install.change_profile(self.profile, install=True)
        self.assertFalse(self.theme.exists())
        self.assertFalse(self.css.exists())
        self.assertFalse(self.js.exists())
        self.assertEqual(self.toolbar_theme.read_bytes(), b"/* Foreign stylesheet */\n")

    def test_refuses_incomplete_block_before_writing(self):
        self.js.write_bytes(b"// BEGIN arc-dark-firefox\n")
        with self.assertRaisesRegex(ValueError, "Incomplete or duplicate"):
            install.change_profile(self.profile, install=True)
        self.assertFalse(self.chrome.exists())

    @unittest.skipUnless(os.name == "posix", "POSIX file modes")
    def test_preserves_existing_config_mode(self):
        self.js.write_bytes(b"// local settings\n")
        self.js.chmod(0o640)
        install.change_profile(self.profile, install=True)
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
        with (patch.object(sys, "argv", ["install.py", "install"]),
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
