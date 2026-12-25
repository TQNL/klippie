# Klippie

A lightweight, **100% offline Windows 11-style clipboard & input panel (`Win + V` / `Win + .`)** for **KDE Plasma 6 Wayland** — sister project to [Snippie](https://github.com/TQNL/snippie).

> **Status (`v0.1.0` — Scaffold):** Repository and project structure only. Core implementation (`v1.0.0`) is up next once the Windows 11 visual and behavior reference pass is complete.

## Context

Klippie was started alongside [Snippie](https://github.com/TQNL/snippie) after moving from Windows 11 to KDE Plasma 6 Wayland (Kubuntu 26.04 LTS). KDE's built-in Klipper is solid for storage, but replicating Windows 11's `Win + V` click-to-paste flow on top of Klipper requires fragile glue around async image loading, SQLite diffs, and non-paste actions (delete/pin/clear). Klippie aims to replace that with a clean, self-contained PyQt6 Fluent panel that owns its own Wayland clipboard store and paste lifecycle deterministically.

## Planned Scope (`v1.0.0`)

- **Self-contained Wayland backend:** Direct Wayland clipboard watching (`wl-paste --watch` / `wl-copy`), local SQLite + cached-thumbnail store, and password-manager secret filtering (`x-kde-passwordManagerHint=secret`).
- **Offline-first tabs:** **Clipboard**, **Emoji**, **Kaomoji**, and **Symbols** — intentionally omitting the online GIF tab (zero network calls).
- **Deterministic click-to-paste:** Native support for Click-to-Paste, Pin (survives *Clear all*), Delete, Paste as plain text, and *Clear all* without guesswork or image-load races.
- **Fluent Light/Dark UI:** Automatic KDE theme following, crisp HiDPI icons, smart placement near text caret / cursor (clamped to screen), and `Alt + Tab` / `Esc` / click-outside auto-dismiss.

## AI Disclosure

This project is being built collaboratively with AI coding assistants (primarily Gemini via Antigravity) under human direction, requirements, visual feedback, and live testing on KDE Plasma 6 Wayland. Review the code before relying on it in your own setup, as it is tailored around a personal KDE Wayland workflow rather than broad multi-distro packaging.

## License

Licensed under the [MIT License](LICENSE).
