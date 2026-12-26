import asyncio, io, json, os, subprocess, sys, time, traceback, wave
from pathlib import Path
import httpx
from elevenlabs.client import ElevenLabs, AsyncElevenLabs
import elevenlabs
repo = Path.cwd(); out = Path(os.environ["OMNIVOICE_DATA_DIR"]) / "el out"; out.mkdir(exist_ok=True)
sample = repo / "backend/assets/samples/demo_voice.wav"; ROOT = "http://127.0.0.1:3900/elevenlabs"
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
    c = ElevenLabs(base_url=ROOT, timeout=1200); say("sdk", elevenlabs.__version__ if hasattr(elevenlabs, "__version__") else "?")
    step("voices.search", lambda: [v.voice_id for v in c.voices.search().voices])
    step("voices.get_all", lambda: len(c.voices.get_all().voices))
    step("voices.settings.get_default", lambda: str(c.voices.settings.get_default()))
    step("models.list", lambda: len(c.models.list()))
    step("path sent as a file", lambda: c.voices.ivc.create(name="Path", files=[str(sample)]).voice_id)
    say("whisper", heard(sample))
    vid = step("voices.ivc.create", lambda: c.voices.ivc.create(name="Agent \u5f20", files=[sample.open("rb")], labels={"language": "en"}).voice_id) or "default"
    step("voices.get", lambda: str(c.voices.get(voice_id=vid)))
    step("voices.settings.get", lambda: str(c.voices.settings.get(voice_id=vid)))
    step("tts.convert mp3", lambda: heard(save("a.mp3", c.text_to_speech.convert(voice_id=vid, text=T, model_id="eleven_multilingual_v2", output_format="mp3_44100_128"))))
    step("tts.stream pcm", lambda: heard(pcm(save("b.pcm", c.text_to_speech.stream(voice_id=vid, text=T + " My sister reads a book.", model_id="eleven_flash_v2_5", output_format="pcm_16000")), 16000)))
    step("tts.convert opus", lambda: heard(save("c.ogg", c.text_to_speech.convert(voice_id=vid, text=T, model_id="eleven_v3", output_format="opus_48000_64"))))
    def ts():
        r = c.text_to_speech.convert_with_timestamps(voice_id=vid, text=T, model_id="eleven_multilingual_v2"); a = r.alignment
        return ["".join(a.characters) == T, a.character_end_times_seconds[-1], len(r.audio_base_64)]
    step("tts.with_timestamps", ts)
    step("tts.stream_with_timestamps", lambda: [len(x.audio_base_64) for x in c.text_to_speech.stream_with_timestamps(voice_id=vid, text=T, model_id="eleven_multilingual_v2")])
    def words():
        yield "The farmer kept "; yield "every apple in a box. "; yield "It was late."
    c.text_to_speech._ws_base_url = "ws://127.0.0.1:3900/elevenlabs"
    step("tts.convert_realtime", lambda: heard(save("rt.mp3", c.text_to_speech.convert_realtime(voice_id=vid, text=words(), model_id="eleven_flash_v2_5", output_format="mp3_44100_128"))))
    from elevenlabs import DialogueInput
    d = [DialogueInput(text="Good morning.", voice_id=vid), DialogueInput(text="The tea is hot.", voice_id="default")]
    step("text_to_dialogue.convert", lambda: heard(save("d.mp3", c.text_to_dialogue.convert(inputs=d))))
    step("text_to_dialogue.stream", lambda: heard(save("d2.mp3", c.text_to_dialogue.stream(inputs=d))))
    step("speech_to_text.convert", lambda: (lambda r: [r.text, r.language_code, len(r.words)])(c.speech_to_text.convert(file=open(sample, "rb"), model_id="scribe_v1")))
    step("speech_to_speech.convert", lambda: heard(save("s.mp3", c.speech_to_speech.convert(voice_id=vid, audio=open(sample, "rb"), model_id="eleven_multilingual_sts_v2"))))
    step("sound_effects (not installed)", lambda: len(save("fx.mp3", c.text_to_sound_effects.convert(text="rain")).read_bytes()))
    step("audio_isolation (not downloaded)", lambda: len(save("iso.mp3", c.audio_isolation.convert(audio=open(sample, "rb"))).read_bytes()))
    h = step("history.list", lambda: [(x.history_item_id) for x in c.history.list(page_size=3).history])
    if h:
        step("history.get", lambda: str(c.history.get(h[0])))
        step("history.get_audio", lambda: len(b"".join(c.history.get_audio(h[0]))))
        step("history.delete", lambda: str(c.history.delete(h[0])))
    step("bad voice", lambda: b"".join(c.text_to_speech.convert(voice_id="JBFqnCBsd6RMkjVDRZzb", text="Hi.", model_id="eleven_v3")))
    async def aio():
        a = AsyncElevenLabs(base_url=ROOT, timeout=1200); b = b""
        async for x in a.text_to_speech.stream(voice_id=vid, text=T, model_id="eleven_flash_v2_5", output_format="mp3_22050_32"): b += x
        return heard(save("as.mp3", b))
    step("async tts.stream", lambda: asyncio.run(aio()))
    clip = out / "clip.mp4"; subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=6", "-i", str(sample), "-shortest", str(clip)], check=True)
    step("argos pack", lambda: httpx.post("http://127.0.0.1:3900/engines/translation/argos/packs/install", json={"source_lang": "en", "target_langs": ["es"]}, timeout=900).text)
    def dub():
        j = c.dubbing.create(file=("clip.mp4", clip.open("rb"), "video/mp4"), source_lang="en", target_lang="es", name="Demo"); st = None
        for _ in range(300):
            st = c.dubbing.get(j.dubbing_id)
            if st.status != "dubbing": break
            time.sleep(5)
        r = [st.status, str(getattr(st, "error", None))[:300]]
        if st.status == "dubbed": r.append(len(b"".join(c.dubbing.audio.get(dubbing_id=j.dubbing_id, language_code="es"))))
        r.append(str(c.dubbing.delete(j.dubbing_id))); return r
    step("dubbing", dub)
    js = Path(os.environ["OMNIVOICE_DATA_DIR"]) / "js"; js.mkdir(exist_ok=True); (js / "package.json").write_text('{"type":"module"}'); (js / "p.mjs").write_text((repo / "bookproof/el.mjs").read_text(encoding="utf-8"), encoding="utf-8")
    subprocess.run("npm i --silent --no-audit --no-fund @elevenlabs/elevenlabs-js", shell=True, cwd=js, check=False)
    r = subprocess.run(["node", "p.mjs", vid, str(sample)], cwd=js, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200); print(r.stdout, r.stderr[-1500:], flush=True)
    for f in ("js.mp3", "jsrt.mp3"):
        if (js / f).exists(): say("js heard", f, heard(js / f))
    step("voices.delete", lambda: str(c.voices.delete(vid)))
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
