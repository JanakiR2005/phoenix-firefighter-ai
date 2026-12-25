"""
AI PC receiver and live dashboard.

Receives detection events from the Android app:
  - Sound Classifier  -> source: "audio"  (emergency sound, severity, proximity)
  - Object Detection  -> source: "vision" (detected objects + scores)
and status updates from the Arduino UNO Q:
  - Firefighter safety -> source: "safety" (fall, gas, temperature, humidity)

Run on the AI PC:
    pip install flask
    python server.py

Then open http://localhost:5000 for the live dashboard.
The phone and UNO Q must be on the SAME Wi-Fi and point at this PC's IP
(find it with `ipconfig` -> IPv4 Address, e.g. 192.168.1.42).
"""

import json
import time
from collections import deque
from flask import Flask, request, jsonify

app = Flask(__name__)

EVENTS = deque(maxlen=200)   # phone events, newest last
SAFETY = deque(maxlen=200)   # UNO Q updates, kept apart because they arrive twice a second
LOG_FILE = "events.jsonl"    # every event is also appended here (one JSON per line)


@app.post("/event")
def receive_event():
    data = request.get_json(force=True, silent=True) or {}
    data["received_at"] = time.strftime("%H:%M:%S")
    if "decision" in data and "source" not in data:   # the UNO Q sends no source
        data["source"] = "safety"
    data["received_ts"] = time.time()
    (SAFETY if data.get("source") == "safety" else EVENTS).append(data)
    print_event(data)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(data) + "\n")
    return jsonify(ok=True)


def print_event(e):
    """One readable line per event, in real time."""
    t = e.get("detected_at", e["received_at"])
    if e.get("source") == "audio":
        print(f"[{t}] AUDIO  | {e.get('label','?'):<25} "
              f"{e.get('severity',''):<8} {round(e.get('score',0)*100):>3}%  "
              f"{e.get('proximity','')} ({e.get('proximity_range','')})")
    elif e.get("source") == "vision":
        objs = ", ".join(f"{o['label']} {round(o['score']*100)}%"
                         for o in e.get("objects", []))
        print(f"[{t}] VISION | {objs}")
    elif e.get("source") == "safety":
        temp = (e.get("temp") or {}).get("celsius")
        gas = (e.get("gas") or {}).get("raw", "?")
        print(f"[{e['received_at']}] SAFETY | {e.get('decision')} | gas {gas} | "
              f"temp {temp if temp is not None else '--'}")
    else:
        print(f"[{t}] ?????? | {e}")


@app.get("/events")
def list_events():
    return jsonify(list(EVENTS)[::-1])   # newest first


@app.get("/safety")
def safety_status():
    """Latest UNO Q update, its age in seconds, and the most recent changes of status."""
    updates = list(SAFETY)
    changes = [u for prev, u in zip([{}] + updates, updates)
               if u.get("decision") != prev.get("decision")]
    latest = updates[-1] if updates else None
    age = time.time() - latest["received_ts"] if latest else None
    return jsonify(latest=latest, age=age, changes=changes[::-1][:8])


@app.get("/")
def dashboard():
    return """<!doctype html>
<html><head><title>AI PC — Live Detections</title>
<style>
 body{font-family:system-ui,sans-serif;background:#0f1115;color:#e8e8e8;margin:0;padding:24px}
 h1{font-size:20px} .cols{display:flex;gap:24px;flex-wrap:wrap}
 .col{flex:1;min-width:320px}
 .card{background:#1a1e26;border-radius:10px;padding:10px 14px;margin-bottom:8px;
       border-left:4px solid #555}
 .audio{border-left-color:#e05555}.vision{border-left-color:#4d9de0}
 .label{font-weight:600}.meta{color:#9aa0aa;font-size:13px}
 .safety{background:#1a1e26;border-radius:10px;padding:14px;margin-bottom:20px}
 .status{font-size:22px;font-weight:700;padding:10px 14px;border-radius:8px;background:#444}
 .status.ok{background:#1f7a4d}.status.warn{background:#a65f00}.status.danger{background:#b3261e}
 .tiles{display:flex;gap:12px;flex-wrap:wrap;margin:12px 0}
 .tile{flex:1;min-width:130px;background:#262b35;border-radius:8px;padding:10px 12px}
 .tile.alert{background:#b3261e}.tile b{display:block;font-size:20px}
 .CRITICAL{color:#ff6b6b}.HIGH{color:#ffb056}.MEDIUM{color:#ffd93d}
</style></head><body>
<h1>🖥️ AI PC — Live Detections</h1>
<div class="safety"><h2>🧑‍🚒 Firefighter safety (Arduino UNO Q)</h2>
 <div class="status" id="status">Waiting for the UNO Q</div>
 <div class="tiles" id="tiles"></div><div class="meta" id="changes"></div></div>
<div class="cols">
 <div class="col"><h2>🔊 Audio (Sound Classifier)</h2><div id="audio"></div></div>
 <div class="col"><h2>📷 Vision (Object Detection)</h2><div id="vision"></div></div>
</div>
<script>
async function tick(){
  const r = await fetch('/events'); const evs = await r.json();
  for (const src of ['audio','vision']){
    const el = document.getElementById(src);
    el.innerHTML = evs.filter(e=>e.source===src).slice(0,25).map(e=>`
      <div class="card ${src}">
        <span class="label">${e.label??'?'}</span>
        <span class="${e.severity??''}">${e.severity??''}</span>
        <div class="meta">
          ${e.score!==undefined?Math.round(e.score*100)+'% conf':''}
          ${e.proximity?(' • '+e.proximity+' ('+(e.proximity_range??'')+')'):''}
          ${e.objects?(' • '+e.objects.map(o=>o.label+' '+Math.round(o.score*100)+'%').join(', ')):''}
          • detected ${e.detected_at??'?'} • received ${e.received_at}
        </div>
      </div>`).join('');
  }
}
function tile(name, value, alert){
  const d = document.createElement('div'); d.className = 'tile' + (alert ? ' alert' : '');
  const b = document.createElement('b'); b.textContent = value;
  d.append(name, b); return d;
}
async function safety(){
  const s = await (await fetch('/safety')).json();
  if (!s.latest) return;
  const e = s.latest, st = document.getElementById('status'), stale = s.age > 5;
  const warn = ['GAS WARNING','HEAT WARNING'].includes(e.decision);
  st.textContent = stale ? `No update for ${Math.round(s.age)} s. Last status: ${e.decision}` : e.decision;
  st.className = 'status ' + (stale ? '' : e.decision === 'NORMAL' ? 'ok' : warn ? 'warn' : 'danger');
  const fall = e.fall ? (e.fall.label === 'FALL' ? 'Fall' : 'No fall') : (e.posture ?? '--');
  const t = e.temp?.celsius, h = e.humidity?.percent;
  document.getElementById('tiles').replaceChildren(
    tile('Motion', fall, fall === 'Fall' || fall === 'FELL DOWN'),
    tile('Gas (raw)', e.gas?.raw ?? '--', e.gas?.alert),
    tile('Temperature', t == null ? '--' : t.toFixed(1) + ' °C', e.temp?.alert),
    tile('Humidity', h == null ? '--' : Math.round(h) + ' %', false));
  document.getElementById('changes').textContent = 'Recent changes: ' +
    s.changes.map(c => `${c.received_at} ${c.decision}`).join('  •  ');
}
setInterval(tick, 1000); tick();
setInterval(safety, 1000); safety();
</script></body></html>"""


if __name__ == "__main__":
    # host 0.0.0.0 so phones on the Wi-Fi can reach it
    app.run(host="0.0.0.0", port=5000)
