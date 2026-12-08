# Brief: new sets and monsters (3 builders in parallel)

Quality bar: `fairground_pier` (set) and `angler` (monster). Every new set and monster must be at least
that detailed. Procedural and seeded only: no downloads, images, HDRIs or add-ons.

## Tools (run everything from `cinematic/`)
```
B="/Users/samuelwhitehall/Desktop/youtube test/tools_bin/Blender5.app/Contents/MacOS/Blender"
"$B" -b --factory-startup -P tools/build_environment.py -- <set_id>         # build a set (~2 s)
python3 check_scene.py shots/<set_id>_demo.json                              # must print OK
"$B" -b --factory-startup -P render_shot.py -- shots/<set_id>_demo.json out/<set_id>_stills --times 1.0,4.0,7.0,10.0 --res 960
../.venv/bin/python   # has Pillow, for contact sheets / downscaling before you look at images
```
About 2 s per frame and about 7 s of startup. Three builders share one GPU, so expect slower renders. Do NOT
render full sequences or mp4s: stills only.

## Where your code goes (plugin folders, auto-loaded)
- **Set**: `tools/sets/<set_id>.py` defines `build(kit, K)`, where K is the `tools/build_environment.py`
  module. Model it on `build_fairground_pier(kit)` in that file: same return value, same collections,
  `kit.spawn`, `kit.waypoint`, `kit.water`, `kit.water_z`, and `K.audit(...)`. Reuse every kit function through K:
  - shapes: K.bm_box, K.bm_beam, K.bm_rod, K.bm_ball, K.bm_poly_slab, K.text_bm;
  - building parts: K.window, K.gutter, K.downpipe, K.railing, K.picket_fence, K.awning;
  - lights and props: K.string_lights, K.plight, K.glow_obj, K.flicker_mat, K.street_lamp, K.wall_lantern, K.bench, K.litter_bin;
  - sky and scenery: K.moon_and_clouds, K.fog_bank, K.far_town, and so on.

  Use grep to find signatures; don't read the whole 2,700-line file.
- **Your own reusable kit functions**: `tools/sets/_kit_<builder letter>.py` (a leading underscore means it
  isn't loaded as a set). Import it from your set files with
  `sys.path.insert(0, os.path.dirname(__file__)); import _kit_a as KA`.
- **Monster rig (pure Python, NO bpy)**: `scenekit/kinds/<kind>.py` defines
  - `KIND = {"height", "box", "fill", "rig": "<kind>", "anchors": {...}}`, with the same schema as `pieces.KINDS["angler"]`;
  - `pose(e, t) -> {"loc", "rot", "scale", "R", "live": {anchor_name: local point}, ...}`.

  The box must contain the whole body at every pose. Beat keys come from the shot-list entry, e.g.
  `e.get("rise")`, `e.get("strike")` as `{"at", "dur"}`. Use `pieces.ramp`, `spring_ramp` and `lunge_spring`
  for overshoot. Copy the angler's `pose()` pattern.
- **Monster builder (Blender)**: `scenekit/monsters/<kind>.py` defines `BUILDER`, a `centerpiece.HeroPiece`
  subclass modelled on `Angler`: `__init__(entry, col, water_z)`, `update(t, cam_pos)`, and `place(t)` using your
  rig's pose. Import helpers from `scenekit.centerpiece` (`_Solid`, `_Tubes`, `_Membrane`, `_follow`, `_set_co`,
  the node helpers `_val`, `_tnoise` and the rest) rather than copying them.
- **Main scene**: `shots/<set_id>_demo.json`, about 12 s with 5–6 shots, featuring one of your monsters. It covers a waypoint
  glide, `drone_wide`, `low_hero`, an over-the-shoulder (a `"cast"` stand-in on a spawn plus a waypoint
  shot with `"on": "piece:<id>"`) and a `macro_insert` on the monster's hero feature. Time the beats to the cuts. Copy
  `shots/fairground_pier_demo.json`.

## Do NOT edit shared files
Don't touch:
- render_shot.py, check_scene.py, tools/build_environment.py;
- scenekit/{common,pieces,camera,lighting,materials,centerpiece,envload,cast}.py;
- the other builders' files.

The other two builders edit in parallel, and any edit to a shared file breaks them. If something shared
truly blocks you, work around it in your own files and say so in your report. Never commit, push or
delete other files.

## Per set (each one must have all of this)
- **Geometry**: bevels and real thickness, trim, gutters and downpipes, windows with sills and mullions,
  shutters, signage, railings with individual balusters, string lights or wires, and layered depth from
  foreground to midground to far background with a skyline or silhouette.
- **Materials**: use materials.pbr pattern kinds, wet/stain/moss where it fits, and a rand tint on every repeated element.
  Nothing may tile visibly in drone_wide.
- **Lighting**: at least 8 practicals, each with a visible fixture and base_energy; varied emissive windows,
  one of them flickering; one motivated cool source. Pick a recommended_lighting preset:
  twilight_dusk, moonlit_night, golden_hour or moody_interior.
- **Animation**: at least 4 animated elements (use the existing animation tags; grep envload.py).
- **Anchors**: at least 4 spawns on WALK surfaces, and at least 4 waypoints (crane, low hero, OTS, reveal) with clear sightlines.
  `K.audit` must say OK.
- **Distinct**: each set must look clearly different from the fairground and from your other sets (palette, architecture,
  props, silhouette).

## Per monster
- A layered silhouette, and a hero shader with subsurface, clear coat, layered noise and emissive accents.
- A macro target, and at least 3 cue beats, each with spring overshoot and lagging secondary motion.
- A rim light shown only once the body is visible (volume_factor 0), and a feature glow.
- Ground or water interaction, depending on the set.
- It must work both with `water_z` = None (ground) and on water.
- It must read clearly at drone_wide and hold up at macro.

## Loop for each item
1. Build, audit OK.
2. Write the shot list and run the checker until it prints OK.
3. Render 4 stills at 960 and look at one small contact sheet. Fix what you see, at most 2–3 rounds.
4. The **gallery photo** is the user's one photo of the item. For a set:
   `"$B" -b --factory-startup -P render_shot.py -- shots/<set_id>_demo.json out/gallery_tmp/<set_id> --times <best t> --res 1080`,
   then copy it to `out/gallery/set_<set_id>.png`. For a monster, use its best hero frame in one of your
   sets, copied to `out/gallery/monster_<kind>.png`.
5. Re-run `python3 check_scene.py shots/demo.json` and `shots/fairground_pier_demo.json`. Both must still print OK.

Keep your context lean: grep, then read only the parts you need. Look at downscaled contact sheets, not
full-size frames.

## Report (your final message)
Per item: the id, what makes it detailed (2–3 lines), the gallery photo path, check status, and anything not right.
