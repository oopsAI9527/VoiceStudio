import asyncio, io, json, os, subprocess, sys, time, traceback, wave
from pathlib import Path
import httpx
import openai
from openai import OpenAI, AsyncOpenAI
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
T = "The library opens at nine in the morning."
def run():
    c = OpenAI(base_url=ROOT, api_key="local", timeout=1200); say("sdk", openai.__version__)
    def stt(fmt, **k):
        r = c.audio.transcriptions.create(model="whisper-1", file=sample.open("rb"), response_format=fmt, **k); return r if isinstance(r, str) else r.model_dump_json()
    step("stt with no model", lambda: stt("json"))
    say("whisper", heard(sample))
    step("models.list", lambda: [m.id for m in c.models.list()])
    step("models.retrieve", lambda: c.models.retrieve("tts-1").id)
    step("models.retrieve wrong", lambda: c.models.retrieve("nope").id)
    vid = httpx.post("http://127.0.0.1:3900/profiles", data={"name": "Agent \u5f20", "language": "English"}, files={"ref_audio": ("a.wav", sample.read_bytes(), "audio/wav")}, timeout=300).json()["id"]
    for fmt in ("mp3", "opus", "aac", "flac", "wav"):
        def one(fmt=fmt):
            p = out / ("a." + fmt); c.audio.speech.create(model="tts-1", voice=vid, input=T, response_format=fmt).write_to_file(p); return heard(p)
        step("speech " + fmt, one)
    step("speech pcm", lambda: heard(pcm(save("a.pcm", c.audio.speech.create(model="gpt-4o-mini-tts", voice="alloy", input=T, response_format="pcm", instructions="Speak calmly.").content), 24000)))
    step("speech by name", lambda: len(c.audio.speech.create(model="tts-1", voice="Agent \u5f20", input=T).content))
    step("speech empty", lambda: len(c.audio.speech.create(model="tts-1", voice=vid, input="").content))
    step("speech speed", lambda: len(c.audio.speech.create(model="tts-1-hd", voice="alloy", input=T, speed=1.3).content))
    def streamed(fmt):
        p = out / ("st." + fmt)
        with c.audio.speech.with_streaming_response.create(model="tts-1", voice=vid, input=T + " It was late.", response_format=fmt) as r: r.stream_to_file(p)
        return heard(pcm(p, 24000) if fmt == "pcm" else p)
    step("speech stream mp3", lambda: streamed("mp3")); step("speech stream pcm", lambda: streamed("pcm"))
    def sse():
        import base64
        b, kinds = b"", []
        with c.audio.speech.with_streaming_response.create(model="gpt-4o-mini-tts", voice=vid, input=T, response_format="pcm", stream_format="sse") as r:
            for line in r.iter_lines():
                if line.startswith("data:") and "{" in line:
                    e = json.loads(line[5:]); kinds.append(e["type"]); b += base64.b64decode(e.get("audio", ""))
        return [kinds[:2], kinds[-1], heard(pcm(save("sse.pcm", b), 24000))]
    step("speech sse", sse)
    step("wrong voice", lambda: len(c.audio.speech.create(model="tts-1", voice="nobody", input=T).content))
    step("wrong model", lambda: len(c.audio.speech.create(model="nope", voice="alloy", input=T).content))
    for f in ("json", "text", "srt", "vtt", "verbose_json"): step("stt " + f, lambda f=f: stt(f))
    step("stt words", lambda: len(json.loads(stt("verbose_json", timestamp_granularities=["word", "segment"]))["words"]))
    step("stt gpt-4o", lambda: c.audio.transcriptions.create(model="gpt-4o-transcribe", file=("a.wav", sample.read_bytes()), language="en", prompt="VoiceStudio").text)
    step("stt stream", lambda: [e.type for e in c.audio.transcriptions.create(model="gpt-4o-mini-transcribe", file=sample.open("rb"), stream=True)])
    step("stt diarize", lambda: c.audio.transcriptions.create(model="gpt-4o-transcribe-diarize", file=sample.open("rb"), response_format="diarized_json", chunking_strategy="auto").model_dump_json())
    step("stt chunking", lambda: c.audio.transcriptions.create(model="gpt-4o-transcribe", file=sample.open("rb"), chunking_strategy="auto").text)
    step("stt not audio", lambda: c.audio.transcriptions.create(model="whisper-1", file=("a.wav", b"hello")).text)
    step("translate", lambda: c.audio.translations.create(model="whisper-1", file=sample.open("rb")).text)
    async def aio():
        a = AsyncOpenAI(base_url=ROOT, api_key="local", timeout=1200)
        r = await a.audio.speech.create(model="tts-1", voice=vid, input=T); return heard(save("as.mp3", r.content))
    step("async speech", lambda: asyncio.run(aio()))
    js = Path(os.environ["OMNIVOICE_DATA_DIR"]) / "js"; js.mkdir(exist_ok=True); (js / "package.json").write_text('{"type":"module"}'); (js / "p.mjs").write_text((repo / "bookproof/oa.mjs").read_text(encoding="utf-8"), encoding="utf-8")
    subprocess.run("npm i --silent --no-audit --no-fund openai", shell=True, cwd=js, check=False)
    r = subprocess.run(["node", "p.mjs", vid, str(sample)], cwd=js, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200); print(r.stdout, r.stderr[-1500:], flush=True)
    if (js / "js.mp3").exists(): say("js heard", heard(js / "js.mp3"))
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
