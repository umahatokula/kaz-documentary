# Full-screen scenes

The board explains; full screen shows. Mixing them keeps the evidence-board identity and gives viewers real places and moments.

## Board or full screen?

| The narration is about | Show |
|---|---|
| Dates, timelines, routes, distances | Board: map, route, tags |
| Who is linked to whom, competing accounts | Board: cards and strings |
| Reports, rulings, numbers, quotes | Board: paper note, count card, document |
| A real person or a real document | The real photo or scan, pinned. Never an AI stand-in |
| Something that happened: a journey, an arrival, a night, the wait | Full screen |
| Place, weather, mood, an absence | Full screen |

- Hold a scene 4-7 s. Join two or three touching scenes for a longer passage, then go back to the board.
- Do not leave the board for less than 3.5 s, and do not go full screen in the middle of a list, a count or a name being explained.
- Cut back to the board on the line that asks "where", "who", "how many" or "what did they find".
- `fullscreen` share: accents 10-20%, balanced 35-45%, lead 55-65%. `SCENES.share(DUR)` reports it.

## 1. Pictures

`shots.json`: `{"look": "Cinematic documentary still, 35mm film, 2005, muted teal and amber grade, natural light, fine grain", "shots": [{"file": "fs_heli.jpg", "line": "aboard the Ugandan presidential helicopter", "scene": "A plain white ... flying low above dark green hills under a storm ceiling at dusk"}]}`

- One `look` sentence for the whole episode (camera, year, colours, light). A different look per episode.
- `scene`: subject, position in frame, place, weather, time of day. Use only details the script supports: the right aircraft type, terrain, season and time of day.
- `python3 fullscreen.py prompts shots.json` adds the standing rules (no text, logos or insignia; people anonymous; nothing graphic).
- Generate 16:9 at **2K** (2720x1530 in Flow on a paid plan). 1K pictures look soft in the 1440p master. The default is 0 credits; stop if Flow shows more.
- In Flow, take a screenshot after each submit. The prompt box moves once tiles appear, so a click can miss it and the prompt is never sent.
- **Look at every picture at full size.** Models add flag patches, unit badges, pseudo-text and extra people even when told not to. Regenerate it, or paint the detail out (`cv2.inpaint`). A wrong flag is a factual error.
- Save as `<episode>/img/fs_*.jpg`, run `check`, then `depth` (needs `onnxruntime`; run it in the workspace). Ship the `_depth.png` files with the pictures.

## 2. In the board script

`board_engine.py` already has the hook (`SCENES`, `CARD`, `quad_of`). `example_fullscreen_board.py` is a complete one-minute board with five scenes.

1. In `build()`, pin the labelled print and name the card: `add(make_card(FS.print_of(IMG["heli"]), 800), 900, 1050, -3, 5.9); CARD["heli"] = CARDS[-1]`.
2. Bring the camera to that card about a second before the scene and keep it drifting there.
3. Set `SCENES = FS.Scenes([...], quad_of)` (fields are listed at the top of `fullscreen.py`).
4. While a scene covers the screen the camera is free: move it to wherever the picture should land. A scene may leave from one card and return to another (`exit_card`), for example a small print beside the crash pin on the map.
5. For a small card seen at high zoom, build it at a higher resolution (set the global `R` to 6 while calling `make_card`) and store `R=6.0` (and `border`, if changed) on the card.

Moves: `push` to close in, `pull` to reveal, `left`/`right` for travel, `handheld` inside vehicles, `still` for grief. Weather is light: `rain` outside only (not over a windscreen that already has drops), `mist` over hills, `dust` in dry places.

## Clips and captions

- Existing video clips (Flow or Veo reenactments, terrain flyovers) work as scenes too: pass the `.mp4` as `img` with `in` (start second) and optionally `speed` and `flip`. A clip plays inside the scene, so give it `move="still"` or a gentle move. Make its pinned print with `FS.print_of(clip, sec=in, flip=flip)` so the landing matches.
- Clips already carrying their own credit or labels (terrain renders) take `label=None`.
- `caption` types a short line in a tape box (place and date, or whose version a shot shows). Use it instead of a board beat when a fact is one line long.
- `fade_in` / `fade_out` start or end a chapter on a scene from or to black, with no card.
- Prefer each clip once; for a second use take another `in` point and `flip` it.
- In Flow, check that the prompt box is empty after each Enter. A prompt left in the box gets merged with the next one into a single image.

## 3. Sound, promo, checks

- Add `SCENES.cues()` to `"whoosh"` in `cues.json` and `SCENES.busy()` to `busy.json`.
- Stills to check per scene: just before growth, mid-growth, fully open, mid-return, just after. The picture must not jump when it leaves or lands.
- Scenes render inside the board script, so `episode.json` needs no `inserts` entry for them. They are faster than board frames.

## Rules

- The "AI RECONSTRUCTION" label stays on every AI picture, full screen and pinned.
- No recognisable real person. A named person's note never sits on an AI figure as if it were them; keep the note beside a labelled, faceless picture, or use the real photo.
- Show the moment before and the aftermath from far off. Never the impact, wounds or bodies.
- Show one version of a disputed event only while the narration says whose version it is.
- Mark the upload as altered or synthetic content.
