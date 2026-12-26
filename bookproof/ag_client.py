import asyncio, sys, time, traceback, wave, os
from pathlib import Path
lib, vid, sample, out = sys.argv[1:5]; out = Path(out); B = "http://localhost:3900/v1"; T = "The library opens at nine in the morning."
def say(*a): print("PROOF", lib, *[ascii(x)[:500] for x in a], flush=True)
def save(name, data, rate=24000):
    with wave.open(str(out / (name + ".wav")), "wb") as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate); f.writeframes(data)
async def step(name, fn):
    t = time.time()
    try: say(name, "ok", f"{time.time()-t:.0f}s", await fn(), f"{time.time()-t:.1f}s")
    except BaseException as e: say(name, "FAILED", f"{time.time()-t:.1f}s", type(e).__name__, str(e)); traceback.print_exc(limit=-3)

import re
DOC = Path("docs/agentic-voice.md").read_text(encoding="utf-8").split("## Speak while", 1)[1].split("\n## ", 1)[0]
BLOCKS = [b.replace("<your-voice-profile-id>", vid).replace("<profile-id>", vid) for b in re.findall(r"```python\n(.*?)```", DOC, re.S)]
PARTS = ["The library opens ", "at nine in the morning. ", "It closes at ", "six in the evening. ", "On Sundays the doors ", "stay shut."]
async def pipecat():
    from pipecat.frames.frames import TTSSpeakFrame, TTSAudioRawFrame, TTSStoppedFrame, ErrorFrame, LLMFullResponseStartFrame, LLMFullResponseEndFrame, LLMTextFrame
    from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
    from pipecat.tests.utils import run_test, SleepFrame
    async def speak(name, frames):
        ns = {}; exec(BLOCKS[0], ns); tts = ns["tts"]
        down, up = await run_test(tts, frames_to_send=frames)
        a = [f for f in down if isinstance(f, TTSAudioRawFrame)]
        if a: save(name, b"".join(f.audio for f in a), a[0].sample_rate)
        return [sum(len(f.audio) for f in a), "stops", sum(isinstance(f, TTSStoppedFrame) for f in down), [f.error for f in (*down, *up) if isinstance(f, ErrorFrame)]]
    await step("live, one sentence", lambda: speak("pc_ws", [TTSSpeakFrame(T), SleepFrame(sleep=25)]))
    await step("live, a reply in parts", lambda: speak("pc_ws_parts", [LLMFullResponseStartFrame(), *[LLMTextFrame(p) for p in PARTS], LLMFullResponseEndFrame(), SleepFrame(sleep=60)]))
async def livekit():
    from livekit.plugins import elevenlabs
    from livekit.agents import APIConnectOptions
    import aiohttp
    async with aiohttp.ClientSession() as session:
        def make():
            real = elevenlabs.TTS; ns = {}
            elevenlabs.TTS = lambda **k: real(http_session=session, **k)  # an agent session provides this
            try: exec(BLOCKS[1], ns)
            finally: elevenlabs.TTS = real
            return ns["tts"]
        async def reply(tts, name, parts, **k):
            t = time.time(); first = None; b = b""; rate = 0
            async with tts.stream(**k) as st:
                async def feed():
                    for p in parts: st.push_text(p); await asyncio.sleep(0.2)
                    st.end_input()
                f = asyncio.create_task(feed())
                async for e in st:
                    first = first or round(time.time() - t, 1); b += bytes(e.frame.data); rate = e.frame.sample_rate
                await f
            save(name, b, rate); return ["first sound after", first, "seconds of speech", round(len(b) / 2 / rate, 1)]
        slow = {"conn_options": APIConnectOptions(timeout=60)}
        async def in_session():
            ns = {"tts": make()}; exec(BLOCKS[2], ns); return str(ns["session"].conn_options.tts_conn_options.timeout)
        await step("guide, session", in_session)
        one = make(); await step("guide, live reply", lambda: reply(one, "lk_ws", PARTS, **slow))
        async def interrupted():
            st = one.stream(**slow)
            for _ in range(12): st.push_text(T + " ")
            await asyncio.sleep(2); await st.aclose()
            return await reply(one, "lk_ws_after", ["It closes at six in the evening."], **slow)
        await step("a new reply after an interruption", interrupted)
asyncio.run({"pipecat": pipecat, "livekit": livekit}[lib]())
