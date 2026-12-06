# Arc Dark for Firefox

An Arc Dark–inspired `userContent.css` for Firefox's built-in pages. Replaces Nova's violet accents with Arc blue and gives Settings, Add-ons, Passwords, the private new tab, and other internal pages a slate-gray palette. It leaves ordinary websites and the browser toolbar alone.

![Firefox Downloads settings with slate-gray panels and a blue selected item](docs/settings.png)

| Page background | Cards | Fields | Accent | Links |
| --- | --- | --- | --- | --- |
| `#2F343F` | `#383C4A` | `#404552` | `#5294E2` | `#8ABAF2` |

For matching tabs and toolbars, install [Afnan Khan's Arc Dark Theme](https://addons.mozilla.org/en-US/firefox/addon/arc-dark-theme-we/). The add-on is optional and is not bundled here.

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

The installer saves the stylesheet as `chrome/arc-dark-firefox.css`, adds a marked `@import` to `chrome/userContent.css`, and adds a marked preference to `user.js`. It leaves existing rules and preferences in place. If you already installed this theme manually, keep using that copy or remove just its rules before using the installer.

### Manual: no Python required

1. In `about:config`, set `toolkit.legacyUserProfileCustomizations.stylesheets` to `true`.
2. Open your profile folder from `about:support` and quit Firefox.
3. Create a `chrome` folder inside the profile if needed. Copy [`userContent.css`](userContent.css) into it. If you already have a `userContent.css`, instead save this project's file as `arc-dark-firefox.css` and add `@import url("arc-dark-firefox.css");` at the top of your existing file (after `@charset` if present).
4. Start Firefox.

### Remove

Run the uninstall command if you used the installer. It removes only the managed stylesheet and marked blocks. Firefox retains preferences loaded from `user.js`, so reset `toolkit.legacyUserProfileCustomizations.stylesheets` in `about:config` **only if you don't use any other custom Firefox styles**.

For a manual install, delete the copied stylesheet and remove its import if you added one. If you had pasted the rules into an existing file, remove only those rules. Restart Firefox after removal.

## Compatibility and troubleshooting

- The stylesheet was visually checked on Firefox 161.0.1 (Linux). The installer has separate Linux and Windows CI jobs; this is not a claim of visual testing on Windows or support for every Firefox version.
- If nothing changes, confirm the profile path, stylesheet preference, and that Firefox actually quit. On Windows Store builds, `about:support` may not open the profile folder; try `about:profiles` and use **Root Directory** or select the profile listed by the installer.
- Forced colors and custom contrast settings take precedence. Built-in artwork (including the private browsing badge) and chosen new-tab wallpapers keep their original colors.
- `userContent.css` is an [unsupported Firefox customization](https://support.mozilla.org/en-US/kb/firefox-advanced-customization-and-configuration). Firefox updates can rename internal tokens or selectors. For a bug report, share the Firefox version, OS, affected `about:` URL, and a screenshot with personal details removed. Do not share your profile directory.

## Contributing

Run `python -m unittest discover -s tests -v`. For stylesheet changes, check `about:preferences`, `about:addons`, and at least one normal website. Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) for commit messages (for example, `fix(theme): restore focus contrast`).

## Credits and license

The original stylesheet and installer in this repository are licensed under the [MIT License](LICENSE). The palette is inspired by [Arc](https://github.com/jnsh/arc-theme) and [Arc Dark Theme by Afnan Khan](https://addons.mozilla.org/en-US/firefox/addon/arc-dark-theme-we/) ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)). Neither upstream project nor any of its assets is bundled or relicensed here. This is an independent project, not affiliated with Mozilla.
