import logging, os, re, shutil, sys, tempfile, time, traceback
sys.path[:0] = ["backend", "."]
from pathlib import Path
engine = sys.argv[1]
data = Path(os.environ["OMNIVOICE_DATA_DIR"])
if __name__ == "__main__":
    from services import sidecar_install as si
    if si.get_spec(engine):
        r = si.start_install(engine); print("install", r, flush=True)
        while r["status"] == "started" and si._jobs[engine]["state"] == "running": time.sleep(1)
        if r["status"] == "started":
            j = si._jobs[engine]; print("PROOF install", j["state"], j.get("error"), j.get("remediation"), flush=True)
            if j["state"] != "succeeded": print("\n".join(list(j["log"])[-40:])); sys.exit(1)
    from services.tts_backend import get_backend_class
    import soundfile as sf
    voice = data / "\u6211\u7684\u58f0\u97f3 sample.wav"
    shutil.copy("backend/assets/samples/demo_voice.wav", voice)
    b = get_backend_class(engine)()
    print("PROOF available", b.is_available(), flush=True)
    kw = {} if engine == "kittentts" else {"ref_audio": str(voice)}
    if engine == "cosyvoice" or engine == "voxcpm2": kw["ref_text"] = None
    import collections
    lines = collections.deque(maxlen=20000)
    class Keep(logging.Handler):
        def emit(self, r): lines.append(r.getMessage())
    logging.getLogger().addHandler(Keep()); logging.getLogger().setLevel(logging.INFO)
    text = "The library opens at nine in the morning, and closes late on Friday."
    for i in range(2):
        t = time.time(); wav = b.generate(text, language="en", **kw); sr = b.sample_rate
        print(f"PROOF speech {i+1}: {wav.shape[-1]/sr:.1f}s of audio at {sr} Hz in {time.time()-t:.0f}s, peak {float(wav.abs().max()):.2f}", flush=True)
    if kw: b.generate("See you soon. It is 7 o'clock.", language="en", **kw)
    leak = [x for x in lines if re.search(r"library|nine in the morning|late on Friday|see you soon|clock|public libr", x, re.I)]
    hidden = [x for x in lines if "line hidden" in x]
    print("PROOF log lines", len(lines), "with the text", len(leak), "hidden", len(hidden), flush=True)
    for x in leak[:6]: print("PROOF leak", ascii(x)[:300], flush=True)
    for x in [x for x in lines if x.startswith("[")][-14:]: print("PROOF line", ascii(x)[:170], flush=True)
    out = data / "\u7ed3\u679c.wav"; sf.write(str(out), wav.squeeze().cpu().numpy(), sr)
    getattr(b, "unload", lambda: None)()
    from faster_whisper import WhisperModel
    heard = " ".join(s.text for s in WhisperModel("tiny", device="cpu", compute_type="int8").transcribe(str(out), language="en")[0])
    words = lambda s: re.findall(r"[a-z]+", s.lower())
    want, got = words(text), set(words(heard)); hit = sum(w in got for w in want) / len(want)
    print(f"PROOF heard: {heard.strip()!r} ({hit:.0%} of the words)", flush=True)
    left = [p.name for p in Path(tempfile.gettempdir()).rglob("*.wav")]
    print("PROOF temp wavs while running", left, flush=True)
    sys.exit(0 if hit >= 0.7 else 2)
