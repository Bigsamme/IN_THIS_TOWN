# In This Town Studio

Local pipeline that turns a one-sentence premise into a 9:16 animated Short using
headless Blender, Kokoro/ElevenLabs TTS, faster-whisper word timing and FFmpeg.

## Setup (macOS, Apple Silicon)

```bash
brew install uv espeak-ng ffmpeg
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python tools/setup_check.py --deep
```

Blender ≥ 4.2 is required. The binary is set in `config.yaml` (`blender.path`) or via
`BLENDER_BIN`. The EEVEE engine id is chosen from the version automatically.

Optional environment variables: `ELEVENLABS_API_KEY` (narrator), `ANTHROPIC_API_KEY`
(script writing), `SKETCHFAB_TOKEN` (extra CC0/CC-BY assets).

## Layout

```
assets/    downloaded + normalized .blend sets, characters, props, faces, audio (git-ignored)
engine/    pipeline modules (script, voice, director, animator, camera, lighting, audio, QA, compose)
tools/     setup_check.py, fetch_assets.py, prep_blend.py
episodes/  one folder per generated Short (git-ignored)
tests/     pytest suite
```

## Status

- [x] Step 1 — environment, config, setup check
- [x] Step 2 — automated asset bootstrap (`python tools/fetch_assets.py --bootstrap-starter-pack`, contact sheet: `python tools/asset_sheet.py`)
- [x] R6 look upgrade — procedural authentic R6 cast (`tools/r6_avatar.py`), Roblox clothing templates (`tools/make_outfits.py`), turnaround sheet (`python tools/turnaround.py --cast red mia officer`)
- [x] Full cast — 33-person roster from town-story-engine (names, roles, heights only) with our own R6 looks, plus officer/neighbor/zombie; beards, santa/elf hats, hood, space helmet, hairnet, headphones, bows, elf ears, new hair and outfit styles; lineup sheet `python tools/turnaround.py --all --lineup 9 --out assets/cast_lineup.jpg`
- [x] Step 3 — voice-first pipeline:
  `python -m engine.script_gen "In this town, secrets turn into mice" --format punchline` writes
  `episodes/<slug>/script.json` + `narration.txt` (Claude when signed in, else the offline template writer);
  `python -m engine.voice_align episodes/<slug>` writes `voice.wav` + a verified `timings.json`
  (word ids, seconds and frames, the 0.85 s pause before `[TWIST]`). Kokoro reads at speed 1.0 (it is already
  Shorts-paced); ElevenLabs gets the 1.25x atempo. Slow end-to-end test: `RUN_SLOW=1 .venv/bin/pytest tests/test_voice_align.py`
- [ ] Step 4 — director, animator, camera solver
- [ ] Step 5 — QA contact sheets + composer
- [ ] Step 6 — end-to-end `make_short.py`
