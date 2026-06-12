# VoiceOver

A containerized voice dictation overlay for GNOME Wayland on Fedora. Speak and the transcribed text is injected into whichever application has focus — Cursor, Firefox, gedit, or anything else.

## How it works

- A small GTK4 overlay window sits in the corner of your screen
- Click the microphone button to start listening
- Voice activity detection (WebRTC VAD) captures speech segments
- [whisper.cpp](https://github.com/ggerganov/whisper.cpp) transcribes offline using a local Whisper model
- [ydotool](https://github.com/ReimuNotMoe/ydotool) injects the text via the kernel `uinput` interface — works in any application

Everything runs in a rootless Podman container. Only the `ydotoold` daemon runs on the host (required for `uinput` access).

## Requirements

- Fedora 40+ (or any Linux with GNOME Wayland + PipeWire)
- Podman + podman-compose
- `ydotool` installed on the host
- A Whisper GGML model (downloaded via `make download-model`)

## Quick start

```bash
# 1. Copy and edit environment config
cp .env.example .env
# Set VOICEOVER_MODELS_DIR to a directory where models will be stored

# 2. Download a Whisper model (`small` is the default for lower latency)
make download-model

# 3. Build the container image
make build

# 4. Run
make run
```

The overlay window appears in the top-right corner. Click the microphone icon to start dictating.

## Makefile targets

| Target | Description |
|--------|-------------|
| `make build` | Build the container image |
| `make run` | Start ydotoold (if not running) and launch the container |
| `make stop` | Stop the container |
| `make logs` | Tail container logs |
| `make download-model` | Download the default Whisper model |
| `make shell` | Open a shell inside the container |

## Configuration

Edit `config/settings.toml` to change model, language, VAD aggressiveness, and segmentation.

```toml
model    = "small"
language = "en"

[audio]
vad_aggressiveness = 2
silence_duration   = 0.45
max_segment_duration = 6.0
speech_start_ratio = 0.6
```

Available models: `tiny`, `base`, `small`, `medium`, `large-v3`, `large-v3-turbo`
For dictation, `small` is a better default. Move up to `medium` or `large-v3-turbo` only if you need higher accuracy and can tolerate more latency.

## Environment variables

Copy `.env.example` to `.env` and set:

| Variable | Description |
|----------|-------------|
| `VOICEOVER_MODELS_DIR` | Host path where model `.bin` files are stored |
| `VOICEOVER_MODEL` | Model name (default: `small`) |
| `VOICEOVER_LANGUAGE` | Language code (default: `en`) |

## Autostart on login

To have VoiceOver start automatically when you log in to GNOME:

```bash
make autostart
```

This installs and enables a systemd user service that starts after your graphical session is ready. To disable it:

```bash
systemctl --user disable voiceover.service
```

## Architecture

```
Host
├── ydotoold              — uinput daemon (keyboard injection)
└── Podman container
    ├── GTK4 overlay      — mic button, status, device selector
    ├── WebRTC VAD        — speech activity detection
    ├── whisper.cpp       — offline transcription
    └── ydotool client    → ydotoold socket → uinput → kernel
```

Audio flows: microphone → PulseAudio/PipeWire → ALSA plugin → PortAudio → Python

## Window controls

| Control | Action |
|---------|--------|
| Microphone button | Toggle dictation on/off |
| Audio card button | Select input microphone |
| Pin button | Toggle always-on-top |
| × button | Quit |
