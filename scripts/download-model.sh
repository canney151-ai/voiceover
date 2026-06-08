#!/usr/bin/env bash
# Download a whisper.cpp GGML model from HuggingFace
set -euo pipefail

MODEL="${1:-large-v3-turbo}"
DEST_DIR="${2:-${HOME}/.local/share/voiceover/models}"
FILENAME="ggml-${MODEL}.bin"
DEST="${DEST_DIR}/${FILENAME}"
BASE_URL="https://huggingface.co/ggerganov/whisper.cpp/resolve/main"

mkdir -p "$DEST_DIR"

if [ -f "$DEST" ]; then
    echo "Already downloaded: $DEST"
    exit 0
fi

echo "Downloading $MODEL → $DEST"
echo ""

if command -v curl &>/dev/null; then
    curl -L --progress-bar -o "$DEST" "${BASE_URL}/${FILENAME}"
elif command -v wget &>/dev/null; then
    wget -q --show-progress -O "$DEST" "${BASE_URL}/${FILENAME}"
else
    echo "ERROR: curl or wget required"
    exit 1
fi

SIZE=$(du -h "$DEST" | cut -f1)
echo ""
echo "Done: $DEST ($SIZE)"
