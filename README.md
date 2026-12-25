# Klippie

A lightweight, **100% offline Windows 11-style clipboard & input panel (`Win + V` / `Win + .`)** for **KDE Plasma 6 Wayland** — sister project to [Snippie](https://github.com/TQNL/snippie).

## History & Context

Klippie was built alongside [Snippie](https://github.com/TQNL/snippie) after moving from Windows 11 to KDE Plasma 6 Wayland (Kubuntu 26.04 LTS). KDE's built-in Klipper is capable for clipboard storage, but bolting Windows 11's click-to-paste UX onto Klipper required fragile glue around async image loading, SQLite diffs, and non-paste buttons (trash/star/clear).

Klippie (`v1.0.0`) replaces that split with a clean, self-contained PyQt6 Fluent panel built directly on KWin's native Wayland protocols (`ext-data-control-v1` + `LayerShellQt`):

- **Zero Klipper glue or races:** Watches and serves multi-MIME Wayland clipboard selections (`text/html`, `text/plain`, `image/png`) directly over `ext-data-control-v1` with zero focus-grab popups and zero image re-encoding lag.
- **100% offline:** Includes **Home (`Win + .`)**, **Emoji** (with live search & 6-swatch Fitzpatrick skin tones), **Kaomoji**, **Symbols**, and **Clipboard (`Win + V`)** — intentionally omitting the online GIF tab (zero network calls).
- **Pixel-faithful Windows 11 26H2 Fluent UI:** `360 × 400` logical px Light/Dark adaptive flyout, `Emoji and more [⊞] [.]` draggable header, fixed `76 px` clipboard cards (3-line hard-clipped text, aspect-fit `#D3D3D3`-backed image thumbs), animated inline horizontal `···` slide-out drawer (*Paste as Text* + *Delete*), in-place pinning (survives *Clear all*), smart placement (AT-SPI caret → mouse cursor → bottom-right), and full keyboard navigation.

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

- **`Win + V`**: Toggle **Clipboard history** (click any card to paste and close; click `···` for *Paste as Text* / *Delete*; click Pin to protect from *Clear all* and 25-item FIFO eviction).
- **`Win + .`** / **`Win + ;`**: Toggle **Emoji and more** (type to search emojis, click to insert without polluting Clipboard history).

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
