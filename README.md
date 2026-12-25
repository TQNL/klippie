# Klippie

A lightweight, **100% offline clipboard & input panel (`Win + V` / `Win + .`)** for **KDE Plasma 6 Wayland** — sister project to [Snippie](https://github.com/TQNL/snippie).

## History & Context

Klippie was built alongside [Snippie](https://github.com/TQNL/snippie) after moving from Windows 11 to KDE Plasma 6 Wayland (Kubuntu 26.04 LTS). KDE's built-in Klipper is capable for clipboard storage, but bolting instant click-to-paste UX onto Klipper required fragile glue around async image loading, SQLite diffs, and non-paste buttons (trash/star/clear).

Klippie (`v1.2.5`) replaces that split with a fast, self-contained PyQt6 panel built directly on KWin's native Wayland protocols (`ext-data-control-v1` + per-window `LayerShellQt`):

- **Zero Klipper glue or races:** Auto-reconnecting pure-Python `ext-data-control-v1` watcher & multi-MIME server (`text/html`, `text/plain`, `image/png`) with burst duplicate debouncing, stale Wayland offer/source cleanup, atomic blob/thumbnail writes, orphan sweeping, and zero `wl-copy` focus-grab popups.
- **100% offline, Clipboard-first:** Persistent balanced 5-tab top bar (**Clipboard**, **Home/Recent**, **Emoji** with live search & 6-swatch Fitzpatrick skin tones, **Kaomoji** with auto-shrinking wide pills, and **Symbols**) always visible across all views with a contextual category strip below it on Emoji/Kaomoji/Symbols, plus on-demand **`Ctrl + F`** clipboard filtering (text, HTML, and image dimensions) — zero network calls.
- **Crisp architectural UI & centered spawn:** Roomy `420 × 480` logical px shell that spawns centered on the active monitor via per-window `LayerShellQt::Window::get` (keeping native `xdg_popup` tooltips & smooth Wayland header dragging without focus-drop glitches), filled `18 × 18` Klippie badge header, sharp `4 px`/`2 px` geometry with `1 px` hairline borders, Snippie-matched neutral Light/Dark palettes (`#F3F3F3`/`#FFFFFF` & `#191919`/`#242424`, auto-following KDE Plasma) with strictly one unified accent blue per mode (`#0067C0` Light / `#60CDFF` Dark) across badge, active-tab wash + `2.5 px` bar, focused card tint/border, pins, skin-tone swatches, and search inputs, lazy-built cached picker tabs & in-memory thumbnail cache, fixed `82 px` clipboard cards with dimension/size tooltips, animated inline horizontal `···` slide-out drawer (*Paste as Text* + *Delete*, also via `→` / `←` and layered `Esc`), in-place pinning (survives *Clear all*), and full keyboard navigation directly from search bars.

## AI Disclosure

This project was built collaboratively with AI coding assistants (primarily Gemini via Antigravity), which wrote the bulk of the code and automated checks under iterative human direction, Windows 11 reference measurements, visual feedback, and live testing on KDE Plasma 6 Wayland. Review the code before relying on it in your own setup, as it was tailored around one personal KDE Wayland workflow rather than broad multi-distro packaging.

## Requirements & Install

Tested on **Kubuntu 26.04 LTS (KDE Plasma 6.6, Wayland)**.

- **Runtime:** Python 3, PyQt6, `python3-gi` (`Gio` + optional `Atspi` for caret placement), `ydotool` (`ydotoold` user service + `/dev/uinput` access), `libLayerShellQtInterface.so.6` (optional, for exact Wayland `(x, y)` margins), and `Noto Color Emoji`.

```bash
make install          # User-local (~/.local)
# or:
sudo make install-system   # System-wide (/usr/local)
klippie --daemon
```

### Shortcuts & CLI

- **`Win + V`**: Toggle **Clipboard history** (click or press `Enter` on any card to paste and close; press `Ctrl + F` or click the search icon to filter text/HTML/image dimensions; click `···` or press `→` for *Paste as Text* / *Delete*; click Pin to protect from *Clear all* and 25-item FIFO eviction).
- **`Win + .`** / **`Win + ;`**: Toggle **Emoji and more** (type to search emojis, use arrow keys directly from the search bar to pick a tile, click or press `Enter` to insert without polluting Clipboard history).

```bash
klippie --daemon        # Run warm background daemon
klippie --clipboard     # Toggle Clipboard history
klippie --emoji         # Toggle Emoji and more (Home)
klippie --tab symbols   # Open a specific tab (home|emoji|kaomoji|symbols|clipboard)
klippie --close         # Dismiss panel
klippie --clear         # Clear all unpinned clipboard items
```

## License

Licensed under the [MIT License](LICENSE).
