# Doraemon AI Companion Robot — Interactive Digital Prototype

A browser-based simulator for the diploma final-year project
**"Doraemon AI Companion Robot — Talk · Learn · Assist · Move"**.

## What's inside

| Module | What it simulates |
| --- | --- |
| **Facial LED display** | 8 expressions (Happy, Wink, Laugh, Surprised, Sad, Angry, Love, Sleepy) drawn live on the round face, plus internal *thinking / listening* states, auto-blink, and a talking mouth animation |
| **AI chat** | Simulated cloud-AI pipeline (OpenAI/Gemini): typing indicator → keyword brain covering components, build guide, features, upgrades… Optional speech output (Web Speech API) and 🎤 voice input in Chrome/Edge |
| **Movement** | Self-balancing hoverboard base: hold the D-pad (or WASD/arrow keys), lean physics, wheel spin, speed slider, 💃 dance mode |
| **Sensors** | Simulated **VL53L0X** distance readout with **obstacle auto-stop** (< 16 cm), **charging dock** (drive onto 🔌 to recharge) |
| **Telemetry** | Battery % / voltage (7.4 V 2S Li-ion), TB6612FNG motor PWM, IMU self-balance tilt, INMP441 mic level, speaker state |

## Run it

No build step — any static server works:

```bash
cd prototype
python3 -m http.server 8080
# open http://localhost:8080
```

Or simply open `index.html` in a browser.

## Files

- `index.html` — layout + inline SVG robot (camera mount, LED face, bell, hoverboard base)
- `style.css`  — dark tech theme, stage, d-pad, telemetry cards
- `app.js`     — expression engine, chat brain, movement/collision loop, telemetry

> Prototype note: chat replies run on a local keyword brain so the demo works
> offline; swap `thinkReply()` for a real OpenAI/Gemini API call when the
> hardware (ESP32-S3 + Wi-Fi) is connected.
