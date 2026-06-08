#!/usr/bin/env bash
set -e

# Validate Wayland socket is accessible
if [ -z "$WAYLAND_DISPLAY" ]; then
    echo "[entrypoint] ERROR: WAYLAND_DISPLAY is not set"
    exit 1
fi

WAYLAND_SOCK="${XDG_RUNTIME_DIR}/${WAYLAND_DISPLAY}"
if [ ! -S "$WAYLAND_SOCK" ]; then
    echo "[entrypoint] ERROR: Wayland socket not found at $WAYLAND_SOCK"
    echo "[entrypoint] Check compose.yml volume mounts"
    exit 1
fi

# Validate model exists
MODEL="${VOICEOVER_MODEL:-large-v3-turbo}"
MODEL_PATH="${MODELS_DIR:-/app/models}/ggml-${MODEL}.bin"
if [ ! -f "$MODEL_PATH" ]; then
    echo "[entrypoint] Model not found: $MODEL_PATH"
    echo "[entrypoint] Run:  make download-model MODEL=${MODEL}"
    exit 1
fi

echo "[entrypoint] Wayland: $WAYLAND_SOCK"
echo "[entrypoint] Model:   $MODEL_PATH"
echo "[entrypoint] Starting VoiceOver..."

# gtk4-layer-shell must be preloaded before libwayland-client or
# init_for_window() silently fails to create the layer surface
export LD_PRELOAD=/usr/lib64/libgtk4-layer-shell.so.0

exec "$@"
