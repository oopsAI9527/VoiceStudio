import fs from 'node:fs'; import OpenAI from 'openai';
const [,, vid, sample] = process.argv; const c = new OpenAI({ baseURL: 'http://127.0.0.1:3900/v1', apiKey: 'local', timeout: 1200000 });
const step = async (n, f) => { try { console.log('PROOF js', n, 'ok', JSON.stringify(await f())?.slice(0, 300)); } catch (e) { console.log('PROOF js', n, 'FAILED', e?.name, e?.status, String(e?.message).slice(0, 400).replaceAll('\n', ' ')); } };
await step('models.list', async () => { let n = 0; for await (const _ of c.models.list()) n++; return n; });
await step('speech', async () => { const b = Buffer.from(await (await c.audio.speech.create({ model: 'tts-1', voice: vid, input: 'The library opens at nine in the morning.' })).arrayBuffer()); fs.writeFileSync('js.mp3', b); return b.length; });
await step('stt', async () => (await c.audio.transcriptions.create({ model: 'whisper-1', file: fs.createReadStream(sample) })).text);
await step('stt stream', async () => { const k = []; for await (const e of await c.audio.transcriptions.create({ model: 'gpt-4o-mini-transcribe', file: fs.createReadStream(sample), stream: true })) k.push(e.type); return k; });
await step('wrong voice', async () => (await c.audio.speech.create({ model: 'tts-1', voice: 'nobody', input: 'Hi.' })).status);
