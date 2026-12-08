# Design spec: `fairground_pier` set + `angler` centerpiece

Shared contract for everyone working on this. Project root: `cinematic/` (run every command from there).
Blender 5.3: `"/Users/samuelwhitehall/Desktop/youtube test/tools_bin/Blender5.app/Contents/MacOS/Blender"`.
Pure-Python checker: `python3 check_scene.py <shots.json>`. Pillow (for contact sheets) lives in
`/Users/samuelwhitehall/Desktop/IN_THIS_TOWN/.venv/bin/python`.

## Hard rules
- Procedural + seeded only (no images, HDRIs, downloads, add-ons). Every random choice from a seeded `random.Random`.
- **The reference must not change.** `harbor_pier`, the `lurker` kind and the four presets must build, pass the
  checker and render the same. New material features are opt-in parameters that default to OFF (an existing
  `pbr(...)` call must produce the identical node graph). New animation tags must not touch objects that lack them.
  Baseline stills: `out/demo_baseline/` (from `shots/demo.json --times 1.0,5.6,7.5,9.8 --res 960`).
- `common.py`, `pieces.py`, `camera.py`, `check_scene.py` stay free of `bpy`.
- Comment the *why* in the kit's style. No git commits.

## The set: `fairground_pier` — "Abandoned seaside fairground pier, moonlit night"
Recommended preset `moonlit_night`; must also read well under `twilight_dusk`.
Units metres, +Z up, deck top z = 0, **water z = -1.6** (taller pier: pilings + cross bracing visible).
Like the reference, the shore is +Y and the pier runs out to sea along -Y.

Layout (x, y):
- **Shore promenade** y ∈ [4, 22]: wet tiled/cobbled promenade (WALK). Along y ≈ 12..20 a row of seaside
  buildings facing -y: an amusement arcade (corrugated roof, big sign), boarded-up kiosks, a two-storey hotel
  with balconies + balusters, shutters, gutters, downpipes, awnings. Picket fence segments, benches, bins.
  Background: a town/hill skyline silhouette and a far landmark (e.g. a clifftop lighthouse or church spire)
  at y ≈ 60..120 so wide shots have depth behind the promenade.
- **Pier entrance** y ≈ 2..4: an arch/gateway over the deck with a neon sign (cool cyan/magenta neon = the
  motivated cool source #1, with a real light), a ticket booth beside it.
- **Pier walkway** y ∈ [-30, 3], deck x ∈ [-4.5, 4.5], individual planks with `rand` tint, wet.
  Keep a clear walkway x ∈ [-1.6, 1.6] free of SOLID meshes for its full length (characters walk it,
  cameras glide down it). Game stalls with striped canvas awnings at x ∈ [-4.4, -2.3] and [2.3, 4.4]
  between y -4 and -18 (counters, prizes, signage, bulbs). Railings with individual balusters both edges.
  Paired lamp posts every ~8 m. **String lights** (catenary wire + bulbs) zig-zag between poles over the
  walkway, a few bulbs dead, a few flickering.
- **Side platform** (widening) y ∈ [-34, -18], x ∈ [4.5, 16]: a **Ferris wheel** (radius ~7.5, axle at
  x ≈ 11, y ≈ -26, axle height ≈ 8.5, plane facing ±x so it reads as a disc from the pier) that turns very
  slowly, with gondolas that hang level and sway. It is the main midground silhouette for reveal shots.
  A carousel or helter-skelter on the left side (x ∈ [-16, -4.5], y ∈ [-30, -20]) is welcome.
- **End platform** y ∈ [-36, -30], x ∈ [-7, 7]: wet deck, railing with balusters at y = -36 (the sea edge),
  lantern posts, a fortune-teller kiosk or bait shed, crates, a life-ring, a coin telescope.
  **Nothing SOLID taller than the railing (1.1 m) between x ∈ [-4, 4] at the sea edge**: the reveal waypoints
  look over it at the creature.
- **Sea** y < -36: water plane, buoys (one blinking red), a half-sunk wreck or two, mooring posts.
  The creature rises at **(0, -47, -1.6)**, scale 1.6, yaw 0 (faces +y = the pier).
  Keep x ∈ [-8, 8], y ∈ [-56, -38] free of any set geometry above the water (the creature + foam live there).
- **Moon gap**: an emissive moon disc + lit cloud break low in the sky behind the creature (toward -y,
  elevation ~18–25° from the end platform) plus a cool light motivating it, so the creature and the Ferris
  wheel silhouette against it. A searchlight beam on the far headland is a welcome extra.
- Life (≥ 4, all driven by t in `envload.animate`, new tags allowed): Ferris wheel turning + gondola sway,
  flickering string-light bulbs, swinging signs, flapping awning/tarp, blinking buoy, bobbing wreck/boats,
  drifting fog cards.

Anchors (names are part of the contract; positions are the builder's call within the rules above):
- spawns (≥ 4, on WALK, inside bounds, outside blockers, character height 2 m clear):
  `promenade` (shore, near the arch), `pier_gate` (just inside the arch, y ≈ 0), `stalls` (walkway mid,
  y ≈ -11), `pier_end` (end platform, x ≈ 0, y ≈ -33, yaw 0 = facing out to sea... note spawn yaw is the
  facing used by camera "az"; pick yaw so az = 0 frames the face).
- camera waypoints (≥ 4): `crane_establish` (high crane over the promenade looking down the pier toward
  the sea/wheel), `gate_low` (low hero near the arch looking up at the neon sign / down the walkway),
  `ots_end` (over the shoulder of a character at `pier_end`, looking out over the railing at the creature's
  rise point), `reveal_wheel` (side angle from the left side platform with the Ferris wheel and the creature
  in one frame, clear sightline to (0, -47, ~5)). More are welcome.

## The creature: kind `angler` — "a pale deep-sea leviathan with a lure"
Smooth, organic, wet; contrasts with blocky cast. Built in `scenekit/centerpiece.py` (class `Angler`),
declared in `pieces.KINDS["angler"]`.
- Silhouette: a huge rounded head-and-shoulders rising from the water (think anglerfish × eel), heavy
  underslung jaw with needle teeth, a **lure**: a long arching stalk (tapered Bezier) from the forehead
  carrying a glowing esca bulb in front of the face (the `macro_insert` hero feature; anchor `lure`).
  Secondary forms: a tall dorsal fin membrane stretched between spines (translucent, veined), two pectoral
  fin membranes near the waterline, bony plates/scutes along the back, barnacle clusters, scars,
  small milky eyes (anchor `eye`), an emissive vein network that pulses.
- Hero shader: subsurface, clear coat, layered noise (large mottling + fine pores + scars), emissive veins
  and the lure. Its glow is cold/cyan-green so it contrasts with the amber practicals.
- Acting beats (entry keys, each `{"at": s, "dur": s}`), each with spring overshoot and lagging secondary motion:
  `rise` (as lurker: surfaces from `from` metres below), `lure` (the lure ignites and the stalk lifts and swings,
  tip lagging), `maw` (jaw drops open with overshoot, inner glow, teeth revealed), `lunge` (body pitches and
  surges toward +y then settles back; fins/stalk/membrane lag). Absent keys behave sensibly (fully on, or off for
  lunge).
- Lights: a cold rim/back light that only appears once the body is visible (`volume_factor = 0`), a glow from
  the lure (point light inside the bulb, motivated), optional faint vein glow.
- Waterline: foam rings / ripples / splash where it breaks the surface.
- **Box**: `pieces.KINDS["angler"]["box"]` must contain the body at every beat INCLUDING the full lunge and the
  lure stalk. At scale 1.6, pos (0, -47, -1.6), the world box must stay within y ≤ -39.5 (front) so the pier end
  (railing y = -36) keeps a 3.5 m safety gap for cameras. Height around 5–6 m at scale 1 (8–9 m in the shot).
- Anchors: `eye`, `lure`, `mouth`, `body`, `top` (at minimum). `pieces.state` must keep returning exactly the
  same values for `lurker`; extra keys for the new beats are fine.

## The demo: `shots/fairground_pier_demo.json` (~12 s, 5–6 shots, horror)
Must cover: a waypoint glide, `drone_wide`, `low_hero`, an over-the-shoulder (waypoint `ots_end`), and a
`macro_insert` on `piece:angler:lure` (or `:mouth`). Time the creature beats to the cuts.
