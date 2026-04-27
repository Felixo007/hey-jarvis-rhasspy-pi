# Hey Jarvis

Lokaler Sprachassistent fuer Raspberry Pi 5 mit:

- Wake Word ueber `wyoming-openwakeword`
- Transkription ueber `whisper.cpp`
- lokale LLM-Antworten ueber LiteRT-LM und Gemma
- Sprachausgabe ueber `wyoming-piper`
- Supervisor fuer Sofort-Beep, Zustandslogik, Health Checks und Benchmarks

## Status

Das Projekt ist als echte Python-Codebasis fuer den Pi angelegt. Die Kernlogik, CLI, Konfiguration, Wyoming-Clients, Rhasspy-Integration, Systemd-Units und Tests sind enthalten. Externe Sprachdienste muessen auf dem Raspberry Pi installiert werden.

## Schnellstart

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
cp config/jarvis.toml.example config/jarvis.toml
jarvis --config config/jarvis.toml check
jarvis --config config/jarvis.toml run
```

## Wichtige Befehle

```bash
jarvis --config config/jarvis.toml run
jarvis --config config/jarvis.toml calibrate-audio
jarvis --config config/jarvis.toml benchmark --text "Wie wird das Wetter morgen?"
jarvis --config config/jarvis.toml check
jarvis --config config/jarvis.toml handle-text --text "Erklaere kurz, was du kannst."
jarvis --config config/jarvis.toml render-rhasspy
```

## Architektur

1. `jarvis run` wartet auf das Wake Word.
2. Bei Erkennung wird sofort ein kurzer Earcon abgespielt.
3. Danach nimmt der Recorder die Frage bis Stille auf.
4. Das Audio wird an den STT-Dienst geschickt.
5. Die Antwort wird lokal mit LiteRT-LM generiert.
6. Vollstaendige Saetze werden frueh an Piper geschickt und abgespielt.

## Raspberry-Pi-Hinweise

- Empfohlen: Raspberry Pi 5, 16 GB RAM, Raspberry Pi OS 64-bit
- Speicher: mindestens 64 GB SSD oder grosse microSD
- Audio: USB-Mikrofon plus Lautsprecher
- Standardprofil: `Gemma 3n E2B int4`
- Qualitaetsprofil: `Gemma 4 E2B`

## Rhasspy 3

Das Projekt ist standalone nutzbar, kann aber auch als Rhasspy-3-Baustein verwendet werden:

- `jarvis handle-text` dient als lokaler Handle-Prozess fuer `wyoming-handle-external`
- `jarvis serve-handle` startet einen lokalen Wyoming-Handle-Server fuer Rhasspy 3
- `jarvis render-rhasspy` erzeugt eine Beispiel-`configuration.yaml`
- unter `deploy/systemd/` liegen service templates fuer Pi-Deployment

## Wake-Word-Modell

Die Beispielkonfiguration erwartet ein Modell unter:

`models/wakeword/hey_jarvis.tflite`

Falls du noch keines hast, sind in `scripts/setup_pi.sh` und der Doku Hinweise fuer `piper-sample-generator` und `openWakeWord` enthalten.
