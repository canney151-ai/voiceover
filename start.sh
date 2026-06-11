#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

MODEL="${VOICEOVER_MODEL:-large-v3-turbo}"
MODELS_DIR="$HOME/.local/share/voiceover/models"
mkdir -p "$MODELS_DIR"

if [ ! -f "$MODELS_DIR/ggml-${MODEL}.bin" ]; then
    echo "Model not found: $MODELS_DIR/ggml-${MODEL}.bin"
    echo "Download it first: make download-model MODEL=$MODEL"
    exit 1
fi

if ! pgrep -x ydotoold >/dev/null 2>&1; then
    nohup ydotoold >/dev/null 2>&1 &
    sleep 0.3
    echo "ydotoold started"
fi

VOICEOVER_MODELS_DIR="$MODELS_DIR" podman-compose up -d
echo "VoiceOver started. Run './stop.sh' to quit."
