import asyncio, io, json, os, subprocess, sys, time, traceback, wave
from pathlib import Path
import httpx
repo = Path.cwd(); out = Path(os.environ["OMNIVOICE_DATA_DIR"]) / "oa out"; out.mkdir(exist_ok=True)
sample = repo / "backend/assets/samples/demo_voice.wav"; ROOT = "http://127.0.0.1:3900/v1"
def say(*a): print("PROOF", *[ascii(x)[:420] for x in a], flush=True)
model = None
def heard(p):
    global model
    from faster_whisper import WhisperModel
    model = model or WhisperModel("base", device="cpu", compute_type="int8")
    return " ".join(s.text for s in model.transcribe(str(p), language="en")[0]).strip()
def step(name, fn):
    t = time.time()
    try: r = fn(); say(name, "ok", f"{time.time()-t:.0f}s", r if isinstance(r, (str, int, dict, list, tuple)) else type(r).__name__); return r
    except Exception as e:
        say(name, "FAILED", f"{time.time()-t:.0f}s", type(e).__name__, getattr(e, "status_code", ""), str(getattr(e, "body", None) or e)); traceback.print_exc(limit=-3); return None
def save(name, chunks):
    p = out / name; p.write_bytes(b"".join(chunks) if not isinstance(chunks, bytes) else chunks); return p
def pcm(p, rate):
    w = p.with_suffix(".wav")
    with wave.open(str(w), "wb") as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate); f.writeframes(p.read_bytes())
    return w
def run():
    vid = httpx.post("http://127.0.0.1:3900/profiles", data={"name": "Agent voice", "language": "English"}, files={"ref_audio": ("a.wav", sample.read_bytes(), "audio/wav")}, timeout=300).json()["id"]
    httpx.post(ROOT + "/audio/transcriptions", data={"model": "whisper-1"}, files={"file": ("a.wav", sample.read_bytes())}, timeout=900)
    say("whisper", heard(sample))
    py = repo / "agentenv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    for lib in ("pipecat", "livekit"):
        r = subprocess.run([str(py), "bookproof/ag_client.py", lib, vid, str(sample), str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)
        print(r.stdout, r.stderr[-2500:], flush=True)
    for w in sorted(out.glob("*.wav")): say("heard", w.name, heard(w))
log = open("server.log", "ab"); p = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--app-dir", "backend", "--port", "3900"], stdout=log, stderr=log)
try:
    for _ in range(240):
        try:
            if httpx.get("http://127.0.0.1:3900/health").status_code == 200: break
        except httpx.HTTPError: pass
        time.sleep(1)
    run()
finally:
    p.kill(); log.close()
    for l in [l for l in Path("server.log").read_text(encoding="utf-8", errors="replace").splitlines() if " ERROR " in l or "Traceback" in l or '" 4' in l or '" 5' in l][-25:]: print("PROOF LOG", ascii(l)[:300])
