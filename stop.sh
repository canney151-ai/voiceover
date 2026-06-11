#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

MODELS_DIR="$HOME/.local/share/voiceover/models"
VOICEOVER_MODELS_DIR="$MODELS_DIR" podman-compose down
echo "VoiceOver stopped."
