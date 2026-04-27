#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL_DIR="${INSTALL_DIR:-/opt/hey-jarvis}"
CONFIG_DIR="${CONFIG_DIR:-/etc/hey-jarvis}"

sudo apt-get update
sudo apt-get install -y \
  python3 python3-venv python3-pip \
  git curl wget build-essential cmake \
  alsa-utils libatlas-base-dev rsync

sudo mkdir -p "${INSTALL_DIR}" "${CONFIG_DIR}"
sudo rsync -a --delete "${ROOT_DIR}/" "${INSTALL_DIR}/"

python3 -m venv "${INSTALL_DIR}/.venv"
"${INSTALL_DIR}/.venv/bin/pip" install --upgrade pip
"${INSTALL_DIR}/.venv/bin/pip" install -e "${INSTALL_DIR}"

sudo install -m 0644 "${INSTALL_DIR}/config/jarvis.toml.example" "${CONFIG_DIR}/jarvis.toml" || true
sudo mkdir -p "${CONFIG_DIR}/rhasspy"

sudo python3 - <<EOF
from pathlib import Path

path = Path("${CONFIG_DIR}/jarvis.toml")
text = path.read_text(encoding="utf-8")
text = text.replace("../assets/beep.wav", "${INSTALL_DIR}/assets/beep.wav")
text = text.replace("../models/wakeword/hey_jarvis.tflite", "${INSTALL_DIR}/models/wakeword/hey_jarvis.tflite")
text = text.replace("../models/whisper/ggml-base.bin", "${INSTALL_DIR}/models/whisper/ggml-base.bin")
text = text.replace("../data", "${INSTALL_DIR}/data")
text = text.replace("../models", "${INSTALL_DIR}/models")
text = text.replace("../logs", "${INSTALL_DIR}/logs")
text = text.replace("../deploy/rhasspy/configuration.yaml", "${CONFIG_DIR}/rhasspy/configuration.yaml")
path.write_text(text, encoding="utf-8")
EOF

"${INSTALL_DIR}/.venv/bin/jarvis" --config "${CONFIG_DIR}/jarvis.toml" render-rhasspy --output "${CONFIG_DIR}/rhasspy/configuration.yaml"

cat <<'EOF'
Installation complete.

Next steps:
1. Edit /etc/hey-jarvis/jarvis.toml
2. Place models:
   - models/wakeword/hey_jarvis.tflite
   - models/whisper/ggml-base.bin
3. Install / configure external services:
   - wyoming-openwakeword
   - whisper.cpp server
   - wyoming-piper
   - rhasspy3_http_api
4. Enable the systemd units in deploy/systemd/

Wake word training hint:
  python3 -m piper_sample_generator "hey jarvis" --model <voice.onnx> --max-samples 200 --output-dir samples/hey_jarvis
EOF
