# SoundSticks 5 Light & Sound Control Center

> A Windows desktop control center for the Harman Kardon SoundSticks 5: lighting themes, 7-band EQ, hardware volume, media transport, and ambient-light sync that follows your **Wallpaper Engine** wallpaper.

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D4.svg)](#requirements)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](#run-from-source)

**Unofficial software.** Not affiliated with, authorized, sponsored, or endorsed by Harman Kardon / HARMAN International. Product names and trademarks belong to their respective owners.

![Main window](docs/screenshot-main.png)

## Features

- **6 official lighting themes** (Ocean, Aurora, Blossom, Sunrise, Fireplace, Static) with a continuous `0–100` colour value, global brightness, and 3 speed steps — exactly the integers the protocol expects.
- **Live dome twin**: a 60 fps Qt recreation of the current theme so you can see the speaker's light without looking at it.
- **Wallpaper / Wallpaper Engine sync**: parses Wallpaper Engine's `config.json` and reads the source image of the active wallpaper directly (zero-overhead, unobstructed); falls back to the Windows wallpaper cache, then to GDI screen sampling. Sampling zones: perimeter (default), full, center, top/bottom/left/right, custom rect. The dominant colour is mapped to the closest official theme + colour value, with throttling and a deadzone filter.
- **Audio studio**: 7-band hardware EQ (125 Hz – 8 kHz) with a Bézier response preview and 5 tuned presets; an audio-reactive dome driven by WASAPI loopback capture (no virtual sound card needed), 60 fps FFT with fast-attack / smooth-decay envelopes.
- **Media & volume**: play/pause/prev/next and absolute hardware volume, sent over BLE plus Windows media keys.
- **Always-on conveniences**: tray icon, autostart, keep-awake, one-click save/load of your full preset, dark/light UI.
- **Robust BLE**: automatic reconnect, RPA rotation self-healing, device identified by the control service UUID (never a hard-coded MAC).

## Requirements

Windows 10/11 x64, a BLE 4.0+ adapter, and a paired SoundSticks 5 (standard non-Wi-Fi edition tested).

## Download

See [Releases](../../releases): installer (~128 MB) or portable zip (~207 MB). The binary is unsigned — SmartScreen may warn; build from source if you prefer.

## Run from source

```bash
git clone https://github.com/mrares19/SoundSticks5-Light-Sound-Control-Center.git
cd SoundSticks5-Light-Sound-Control-Center
python -m venv .venv && .venv/Scripts/activate
python -m pip install -r requirements.txt
python run_app.py
```

Options: `--tray`, `--zone perimeter|center|full|top|bottom|left|right`, `--interval <sec>`, `--device <MAC>`.

## Credits

The protocol layer (`tools/`, `docs/`, `results/`, `examples/`, `FACTS.md`) comes from
[neqq3/soundsticks5-protocol](https://github.com/neqq3/soundsticks5-protocol)
(Apache-2.0 for code, CC BY 4.0 for documentation). The desktop application under `app/`
plus the entry points, packaging and installer scripts are additions made in this project
with AI-assisted coding (Antigravity). See [NOTICE](NOTICE) for the modification list.

## License

Code: [Apache-2.0](LICENSE). Documentation and research text: [CC BY 4.0](LICENSE-DOCS).
