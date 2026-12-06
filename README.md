# Arc Dark for Firefox

A standalone Arc Dark–inspired theme for Firefox. It replaces Nova's violet accents with Arc blue and gives the browser UI and built-in pages a slate-gray palette. No add-on is required, and ordinary websites are left alone.

![Firefox Downloads settings with slate-gray panels and a blue selected item](docs/settings.png)

| Page background | Cards | Fields | Accent | Links |
| --- | --- | --- | --- | --- |
| `#2F343F` | `#383C4A` | `#404552` | `#5294E2` | `#8ABAF2` |

- [`userChrome.css`](userChrome.css) colors tabs, toolbars, bookmarks, the address bar, menus, sidebars, and Firefox confirmation dialogs.
- [`userContent.css`](userContent.css) colors Settings, Add-ons, Passwords, the private new tab, and other built-in pages.

## Install

Download the repository as a ZIP from **Code → Download ZIP** and extract it, or clone it. Open a terminal in the extracted folder. **Quit Firefox completely** before editing your profile, and run the installer as your own user, not as administrator or root.

### Automatic: Linux and Windows

Requires [Python 3.11 or later](https://www.python.org/downloads/) and no additional packages. There are no network requests from the installer.

| | Linux | Windows (PowerShell or Command Prompt) |
| --- | --- | --- |
| Install or update | `python3 install.py install` | `py -3 install.py install` |
| List discovered profiles | `python3 install.py list` | `py -3 install.py list` |
| Uninstall | `python3 install.py uninstall` | `py -3 install.py uninstall` |

On Windows, if `py` is unavailable but `python --version` works, use `python` instead of `py -3`.

If more than one initialized profile is found, the script will not pick one for you. Find the profile in `about:support` → **Profile Folder** / **Profile Directory**, then quit Firefox and pass that path (not its parent) with `--profile`:

```bash
python3 install.py install --profile "/path/to/your/firefox/profile"
```

```powershell
py -3 install.py install --profile "C:\path\to\your\firefox\profile"
```

Use the same `--profile` argument for uninstalling. Explicit paths also work when portable or sandboxed installations are not detected. Start Firefox again to see the theme.

The installer saves the two styles as `chrome/arc-dark-firefox-chrome.css` and `chrome/arc-dark-firefox.css`, adds marked imports to `userChrome.css` and `userContent.css`, and adds a marked preference to `user.js`. It leaves existing rules and preferences in place.

If you used the previous installer, run `install` again to add the toolbar style without losing your settings. If you installed the old `userContent.css` by hand, you can keep it and add `userChrome.css` manually, or remove just the old Arc Dark rules and switch to the installer. If you previously used the separate Arc Dark Theme add-on, you can now disable it in `about:addons` → **Themes**. The script doesn't change which browser theme is active.

### Manual: no Python required

1. In `about:config`, set `toolkit.legacyUserProfileCustomizations.stylesheets` to `true`.
2. Open your profile folder from `about:support` and quit Firefox.
3. Create a `chrome` folder inside the profile if needed. Copy `userChrome.css` and `userContent.css` into it. If you only want one part of the theme, copy just the corresponding file.
4. If either file already exists, do not overwrite it. Save the project file under the name shown below and add the matching import at the top of your existing file (after `@charset` if present).
5. Start Firefox.

| Existing file | Save the project file as | Add this import |
| --- | --- | --- |
| `userChrome.css` | `arc-dark-firefox-chrome.css` | `@import url("arc-dark-firefox-chrome.css");` |
| `userContent.css` | `arc-dark-firefox.css` | `@import url("arc-dark-firefox.css");` |

### Remove

Run the uninstall command if you used the installer. It removes only the managed stylesheets and marked blocks. Firefox retains preferences loaded from `user.js`, so reset `toolkit.legacyUserProfileCustomizations.stylesheets` in `about:config` **only if you don't use any other custom Firefox styles**.

For a manual install, delete the copied stylesheets and remove any imports you added. If you had pasted the rules into an existing file, remove only those rules. Restart Firefox after removal.

## Compatibility and troubleshooting

- The styles were checked on Firefox 161.0.1 on Linux with Firefox's default theme active. The installer has Linux and Windows CI jobs; the UI has not been visually tested on Windows.
- If nothing changes, confirm the profile path, stylesheet preference, and that Firefox actually quit. On Windows Store builds, `about:support` may not open the profile folder; try `about:profiles` and use **Root Directory** or select the profile listed by the installer.
- Forced colors and custom contrast settings take precedence. Built-in artwork (including the private browsing badge) and chosen new-tab wallpapers keep their original colors.
- `userChrome.css` and `userContent.css` are [unsupported Firefox customizations](https://support.mozilla.org/en-US/kb/firefox-advanced-customization-and-configuration). Firefox updates can rename internal tokens or selectors. For a bug report, share the Firefox version, OS, affected page or UI element, and a screenshot with personal details removed. Do not share your profile directory.

## Contributing

Run `python -m unittest discover -s tests -v`. For stylesheet changes, check the tabs, address bar, app menu, `about:preferences`, and at least one ordinary website, with no add-on theme active. Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) for commit messages (for example, `fix(theme): restore focus contrast`).

## Credits and license

The original stylesheets and installer in this repository are licensed under the [MIT License](LICENSE). The palette is inspired by [Arc](https://github.com/jnsh/arc-theme) and [Arc Dark Theme by Afnan Khan](https://addons.mozilla.org/en-US/firefox/addon/arc-dark-theme-we/) ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)). Neither upstream project nor any of its assets is bundled or relicensed here. This is an independent project, not affiliated with Mozilla.
