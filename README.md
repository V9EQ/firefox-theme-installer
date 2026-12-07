# Firefox Theme Installer

Install and switch between standalone Firefox themes from one Python script. Each theme colors the tabs, toolbars, address bar, menus, sidebars, and confirmation dialogs as well as built-in pages such as Settings, Add-ons, and the private new tab. No add-ons are required. The styles do not recolor ordinary websites.

## Themes

| Theme ID | Palette | Preview |
| --- | --- | --- |
| [`arc-dark`](themes/arc-dark/palette.css) | Slate gray and Arc blue | [Settings](docs/arc-dark.png) |
| [`absolutely`](themes/absolutely/palette.css) | Coal gray and terracotta | [Settings](docs/absolutely.png) |
| [`absolutely-light`](themes/absolutely-light/palette.css) | Warm off-white and terracotta | [Settings](docs/absolutely-light.png) |
| [`ayu`](themes/ayu/palette.css) | Near-black and amber | [Settings](docs/ayu.png) |
| [`catppuccin`](themes/catppuccin/palette.css) | Mocha: dark slate and mauve | [Settings](docs/catppuccin.png) |
| [`catppuccin-light`](themes/catppuccin-light/palette.css) | Latte: pale gray and mauve | [Settings](docs/catppuccin-light.png) |
| [`dracula`](themes/dracula/palette.css) | Deep gray-violet and bright pink | [Settings](docs/dracula.png) |
| [`github-dark`](themes/github-dark/palette.css) | Blue-black and bright blue | [Settings](docs/github-dark.png) |
| [`github-light`](themes/github-light/palette.css) | White, cool gray, and saturated blue | [Settings](docs/github-light.png) |
| [`lobster`](themes/lobster/palette.css) | Deep navy and coral red | [Settings](docs/lobster.png) |
| [`nord`](themes/nord/palette.css) | Polar blue-gray and frost blue | [Settings](docs/nord.png) |
| [`notion`](themes/notion/palette.css) | Charcoal and muted blue | [Settings](docs/notion.png) |
| [`notion-light`](themes/notion-light/palette.css) | White, warm gray, and muted blue | [Settings](docs/notion-light.png) |

The Codex-inspired themes are unofficial Firefox adaptations. Ayu, Dracula, Lobster, and Nord are dark-only in the referenced catalog.

## Install or switch themes

Requires [Python 3.11+](https://www.python.org/downloads/) on Linux or Windows. No additional packages, admin rights, or network access are needed.

Download and extract the repository ZIP (**Code → Download ZIP**) or clone the repository. Open a terminal in the project folder, **quit Firefox completely**, then run:

| Action | Linux | Windows |
| --- | --- | --- |
| Choose a theme interactively | `python3 install.py` | `py -3 install.py` |
| List themes | `python3 install.py themes` | `py -3 install.py themes` |
| Install or switch to Absolutely | `python3 install.py install absolutely` | `py -3 install.py install absolutely` |
| List Firefox profiles | `python3 install.py list` | `py -3 install.py list` |
| Uninstall the managed theme | `python3 install.py uninstall` | `py -3 install.py uninstall` |

If `py` is unavailable on Windows, use `python` instead. For non-interactive installs, supply the theme ID. Open Firefox again after installing, switching, or uninstalling.

If the installer finds multiple profiles or misses yours, find the exact path in `about:support` → **Profile Folder** / **Profile Directory**, quit Firefox, and pass it to both install and uninstall:

```bash
python3 install.py install absolutely-light --profile "/path/to/your/firefox/profile"
```

```powershell
py -3 install.py install absolutely-light --profile "C:\path\to\your\firefox\profile"
```

The installer writes `chrome/fx-theme-chrome.css` and `chrome/fx-theme-content.css`, adds marked imports to `userChrome.css` and `userContent.css`, and sets the stylesheet preference via a marked block in `user.js`. It leaves unrelated rules and preferences alone and does not change your active Firefox add-on theme. Use Firefox's built-in **System theme** if another theme conflicts.

### Migrating from Arc Dark for Firefox

If you used the old installer, install any theme with the new script. It replaces the old managed Arc Dark files and imports. If you copied the old CSS into your profile **by hand**, remove only that copy or its imports before using the installer. The installer will not overwrite a manual copy it recognizes.

### Export for manual installation

Run `python3 install.py export absolutely --output ./exported-theme` on Linux, or `py -3 install.py export absolutely --output ./exported-theme` on Windows. The output contains two standalone CSS files. Export refuses to overwrite existing files.

1. Set `toolkit.legacyUserProfileCustomizations.stylesheets` to `true` in `about:config`.
2. Open your profile directory via `about:support`, then quit Firefox completely.
3. Copy the exported files into the profile's `chrome` folder (create it if needed). Copy only `userChrome.css` for toolbars and tabs, or only `userContent.css` for built-in pages.
4. If you already have a file with either name, do not overwrite it. Save the exported file under a different name and insert an `@import url("that-file.css");` at the top of your existing stylesheet, after `@charset` if present.
5. Restart Firefox.

### Remove

Use `uninstall` for a managed installation. It removes the managed styles and imports without deleting your own CSS. Firefox may retain the preference from `user.js`: reset it in `about:config` only if you don't use other custom styles. For a manual installation, remove only the exported files and any imports you added.

## Compatibility and troubleshooting

- The themes were checked on Firefox 161.0.1 on Linux with the standard Firefox theme active. CI runs installer tests on Linux and Windows; the browser UI has not been visually checked on Windows.
- Firefox does not officially support [`userChrome.css` or `userContent.css`](https://support.mozilla.org/en-US/kb/firefox-advanced-customization-and-configuration). Some browser elements can change between releases. OS-drawn menus and window borders, built-in artwork, and chosen wallpapers may keep their original appearance. Forced-colors and high-contrast settings take precedence.
- Nothing changed? Check the actual profile and stylesheet preference and make sure Firefox completely exited. On Windows Store builds, `about:profiles` → **Root Directory** can help locate the profile.
- When reporting an issue, include the Firefox version, OS, theme ID, and affected page or UI element. Crop any private information from screenshots. Never share your profile folder.

## Add a palette

Copy [`themes/arc-dark/palette.css`](themes/arc-dark/palette.css) to `themes/<your-theme-id>/palette.css`. Keep the `:root` rule and its custom property names; use six-digit hex values for colors. Theme IDs use lowercase letters, digits, and hyphens. The installer picks up the folder automatically and embeds its palette in the shared UI and page styles in [`shared/`](shared/).

Run `python -m unittest discover -s tests -v`. When changing the shared CSS, also check the tabs, address bar, app menu, settings, and an unthemed web page. Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/).

## Credits and license

The original stylesheets and installer are [MIT-licensed](LICENSE). Arc Dark is inspired by [Arc](https://github.com/jnsh/arc-theme) and [Afnan Khan's Arc Dark Theme](https://addons.mozilla.org/en-US/firefox/addon/arc-dark-theme-we/) ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)). The Codex-inspired palettes use color references from [DexThemes](https://www.dexthemes.com/), linked in each palette file. No upstream theme packages, code, or assets are bundled or relicensed. This independent project is not affiliated with Mozilla, OpenAI, GitHub, or Notion.
