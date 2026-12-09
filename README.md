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
- [x] Step 4 — director, acting, camera solver, Blender episode renderer
  (`engine/director.py`, `engine/acting.py`, `engine/camera_rig.py`, `engine/animator.py`, `engine/render_episode.py`):
  - body language: postures (`slouched_tired`, `hands_on_hips`, `arms_crossed`, `leaning_in_scheming`,
    `cautious_alert`, `deadpan`) with weight shifts and breathing; gestures with anticipation, overshoot and settle
    (`point`, `react_shock`, `fall_back`, `turn_to`, `run_to`, `fumble`, `drop`, `cower`, ...); gaze with eye darts,
    head leading the body, nods on stressed words, slow shakes on negatives, head tilts on the rule
  - staging: rule of three (1 -> 2 -> 5 props, tighter reactions, shorter shots), deadpan townsfolk in locked-off
    shots, a still close-up through the pre-twist pause, a held prop that is fumbled and dropped on the twist,
    partial monster reveals (shadow, frame edge, eye catchlight) before the full one, a last shot that returns to the
    opening frame so the Short loops
  - secondary motion: spring follow-through on hats and hair, background walkers, flickering practicals in tense
    beats, dust / splash puffs on impacts; motivated camera (static deadpan, handheld tension, whip-pans on snaps,
    push-ins on shock, shakes only on scripted hits); faces framed from the front at 3/4
  - variants: `--variants N` options for the hook / twist / reveal, `--pick beat=i`
- [x] Step 5 — sound, QA and assembly (`engine/audio_mix.py`, `engine/qa_validator.py`, `engine/composer.py`):
  synthesized seamless ambience beds, surface-aware footsteps, foley, poofs and squeaks, riser into the twist boom,
  music ducked under the voice and cut for the twist pause; per-beat voice cadence and a punchy final line that
  bridges back into the hook; QA for prop/state/outfit/lighting continuity, teleports, the 180-degree rule,
  sightlines, camera line-of-sight, cut lengths, motivated moves, captions below faces and inside the safe zone
  (the director auto-fixes what it can before QA runs); karaoke captions, -14 LUFS, ffprobe check
- [x] Step 6 — end-to-end:
  `python -m engine.make_short episodes/<slug> --stages plan,qa,variants,render,audio,compose --variants 3`
  writes `variants/<beat>.jpg` option sheets, `frames/`, `mix.wav`, `out.mp4` and the QA / mix / compose reports.
  Re-cut with `--stages render,audio,compose --pick twist=2`. A new premise: `--stages all "In this town, ..."`.
- [x] Step 7 — visuals locked to the narration:
  - dual script: `python -m engine.visual_script episodes/<slug>` proofreads the lines ("It was 15" -> "I was 15",
    doubled words, a repeated ending) and writes `voice_script.json/.txt` (what is heard) and
    `visual_script.json/.md` (what is seen) per beat: `location_id`, `setting_type`, `camera_shot`,
    `hero_choreography`, `other_cast_choreography`, `background_extras_motion` (every walker has a path and a
    reason), `props_and_set_dressing` and `stage_actions` (hero verb, creature verb, anchor, trigger word). A place
    the narration only mentions is never cut to; the location changes only when a line goes there.
  - on-demand sets: `python -m engine.scene_builder supermarket` finds the set in the library or builds the
    procedural one (`cinematic/tools/sets/<set>.py`, no downloads); interiors carry `LOC_/SURF_/LANE_/AISLE_/INDOOR_`
    markers, each raycast at build time to be inside the walls. The director swaps a mismatching `--set`
    (SETTING_MISMATCH) before anything renders. New set: `supermarket_interior` (aisles, checkouts, freezers, deli).
  - director (`engine/stage_visual.py`) follows the visual script: hero verbs (`walk_to`, `back_to`, `run_to`,
    `warp_to` under cuts, hiding, reaching, awe), creature verbs on the spoken word (`engine/creature_verbs.py`:
    `lean_down_to_eye_level`, `point_arm_at`, `turn_back_and_ignore`, `guard_porch_facing_out`,
    `emerge_from_water`, `turn_off_light` on "gone out", `stand_up`), creatures at `INDOOR_*` / porch anchors
  - audio: bed -26 dB / ambience -28 dB under the speech peak, side-chained a further -7 dB inside timings.json word
    windows (140 ms look-ahead), +4 dB swells only in pauses >= 0.45 s, SFX cut to 1.2 s; the voice track ends 0.5 s
    after the last word and a re-spoken ending is flagged
  - QA: SETTING_MISMATCH, UNMOTIVATED_CUT, ANCHOR_MISSING, FROZEN_HERO, AIMLESS_EXTRA, CREATURE_ANCHOR,
    TRIGGER_SYNC, AUDIO_BED
  - `python -m engine.make_short episodes/<slug> --sheet-only` renders one still per shot into labelled
    `sheet_01.jpg`, `sheet_02.jpg`, ... (shot #, time, location [INTERIOR/EXTERIOR], spoken words, hero / cast /
    creature verbs with anchors and directions, props, camera); `--preview 15 35` adds an audio-mixed `preview.mp4`
  - physical staging: every walk is routed (`engine/pathing.py`, grid A* with string-pulling) around shelves,
    counters, carts and people (0.9 m separation); the root travels along the path with the run cycle (no
    treadmill); the creature keeps its robe out of set boxes and leans to eye level with a 1.1-1.4 m face gap;
    a cart named in the script becomes cover between hero and creature (`crouch`); held props come from the
    script (`tools/make_props.py` models `cereal_box`) and are placed / slid on the checkout belt; scared and
    shocked faces get fear / gasp mouths (`tools/make_faces.py`); the checkout is staged across the belt (cashier
    behind the till, customer opposite). QA: CHAR_COLLISION, CHAR_IN_SET, TREADMILL, CREATURE_IN_SET, LEAN_GAP,
    PROP_MISSING
- [x] R15 cast upgrade — every character keeps R6 proportions but is built from R15 blocks (upper arm / forearm /
  hand, thigh / shin / foot) on new `forearm.* hand.* shin.* foot.*` bones (`tools/r6_avatar.py`, `"body": "r6"` in
  a catalog `r6:` spec keeps the old single-block limbs). Walk / sprint / sit clips get knee, ankle and elbow keys
  baked at build time; acting poses use the joints (`crouch` and `pick_up` bend the knees and sink by the leg
  geometry, `hold_item` carries a prop with the elbow bent, `drink` brings the hand to the mouth). Look: clear-coat
  plastic, softer bevels, a per-character rim light (light-linked, follows the camera); faces with catchlights,
  blush, sweat / tear drops and seeded blinks. Rebuild: `python tools/fetch_assets.py --only characters --force`;
  lineup `python tools/turnaround.py --all --lineup 9 --out assets/cast_lineup_r15.jpg`. The R6 builds are kept
  in `assets/_backup/characters_r6/`.
