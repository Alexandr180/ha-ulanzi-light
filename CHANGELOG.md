# Changelog

## 0.4.12

- **Dawn target brightness default is now 50 %** (was 100 %): when no
  brightness is given in the `ulanzi_light.dawn` call and no *target
  brightness* helper is configured in the options, the fade ends at 50 %
  / 4500 K. An explicit service parameter or a configured helper still
  wins.

## 0.4.11

- **The `dawn` scene now respects your target brightness.** Two optional
  **input_number** helpers can be set in the integration options:
  - *target brightness* (1–100 %) — where the dawn fade ends;
  - *target colour temperature* (2700–6500 K) — where it ends.
  The helper value is read **when the scene starts**, so moving the slider
  takes effect on the next run. A brightness/colour temperature given in
  the `ulanzi_light.dawn` service call itself always wins over the helper;
  with no helper set the built-in 100 % / 4500 K applies. This works for
  every entry point: the light card's **dawn** effect, the service, and
  dashboard buttons.

## 0.4.10

- **Scene power-on now waits for the lamp to accept the starting state.**
  When a scene (dawn/dusk) has to switch an off lamp on, it sets the
  starting brightness (1 %) and colour temperature, then **polls the lamp
  until it reports that value back** before sending the power-on command.
  Previously the lamp could still come up at its remembered brightness
  (e.g. 68 %) for a moment. Verified on the hardware: from a remembered
  68 % the lamp now powers on directly at 1 %.

## 0.4.9

- **No bright flash when a scene switches the lamp on**: the lamp remembers
  its last brightness and would light up there for a moment before the new
  value arrived. It was verified on the hardware that it accepts brightness
  and colour-temperature commands while still off — so the scene now sets
  the starting state (1 % / 2700 K) first and only then powers the lamp on;
  it comes up directly at 1 %.

## 0.4.8

- **`dawn` now starts from 1 %** when the lamp is off: it lights up in the
  dimmest state first, then fades up smoothly (previously it jumped straight
  to ~11 % on the first ramp step).
- Dashboard card: live "Lamp now: N % / NNNN K" readout under the light card,
  and kelvin helper step set to 100 to match the ramp.

## 0.4.7

- **dawn and dusk now cancel each other** from every entry point (light
  card effect, `ulanzi_light.dawn/dusk` service, dashboard buttons) — one
  shared scene per light, starting one stops the other.
- **Manual control stops a running scene**: switch on/off, brightness,
  colour temperature, or the `plant` service all cancel a fading dawn/dusk
  and clear the effect marker.
- **Finer ramp steps**: brightness in **1 %** steps and colour temperature
  in **100 K** steps (previously a fixed 15 s per step). The total ramp
  time is unchanged (fast = 5 min, slow = 20 min).
- The light card now keeps its dawn/dusk effect marker while the scene is
  still fading instead of dropping it back to "off" on the first status.

## 0.4.6

- **`plant` was removed from the effect list** — it is now `off` / `dawn` /
  `dusk` only. The `ulanzi_light.plant` service and the "Растения" buttons
  on the dashboard card are unchanged.

## 0.4.5

- The light card's **effect list is now `off` / `dawn` / `dusk`**
  (0.4.6 additionally removed `plant`): the built-in lamp effects (Flash,
  TV, Candle, Strobe 1–3) are no longer exposed, and **dawn** and **dusk**
  were added as effects.
  - **`dawn` (рассвет)** — fades up to 100 % / 4500 K over 5 minutes
    (from the current state, or from 10 % / 2700 K when off);
  - **`dusk` (закат)** — fades down to 8 % / 2700 K over 5 minutes, then off;
  - **`plant` (растения)** — 100 % / 6500 K, as before.
  The effects run the exact same scenes as the `ulanzi_light.dawn/dusk/plant`
  services (fast mode), in the background.
- The turn-on/turn-off `transition` fades were removed — dawn and dusk are
  effects now. The card no longer sets `show_transition`.

## 0.4.4

- Fixed: the **`plant`** growth mode is now exposed as a native light
  **effect** instead of a preset — current Home Assistant core removed
  `preset_mode` from light entities, so 0.4.3 failed to load on them.
  One tap of **Эффект → `plant`** in the light card still sets the
  growth mode (100 % / 6500 K).

## 0.4.3

- **All light features now live in the native light card (the device):**
  - new preset **`plant`** — one tap in the preset picker sets the growth
    mode (100 % / 6500 K); the state survives a Home Assistant restart;
  - **smooth transitions**: turning on with a `transition` runs the dawn
    scene (fade up), turning off with a `transition` runs the dusk scene
    (fade down, then off); enable the transition slider in the light card
    with `show_transition: true`;
  - `dashboard/ulanzi_scenes_card.yaml` (v3) — the light card now has
    `show_transition: true` out of the box.
- `CHANGELOG.md` — history lives in the repository root.

## 0.4.2

- Dashboard card v2 (`dashboard/ulanzi_scenes_card.yaml`): adds a live
  light state block (on/off, brightness, colour temperature, effects,
  direct toggle) on top of the scene buttons, and a separate
  "plant off" button. Set your light entity id in the card.

## 0.4.1

- Dashboard card for the scene services: buttons (dawn/dusk/plant) plus
  sliders for target colour temperature, target brightness and duration
  (`dashboard/ulanzi_scenes_card.yaml`).
- HACS badge in the README now points to this fork.

## 0.4.0

- Scene services: `ulanzi_light.dawn` (fade up to a target),
  `ulanzi_light.dusk` (fade down, then off), `ulanzi_light.plant`
  (full brightness at the growth temperature).
- VL-200Bi tested.

## 0.3.1

- The HACS validation runs with no checks skipped.

## 0.3.0

- The interval of the regular state read can be set in the options (0 = off).
- Own icon.
- VL-120Bi confirmed as tested.

## 0.2.0

- Effects: Flash, TV, Candle, Strobe 1–3.
- The real state is read back from the light after every command and once a
  minute, so changes made on the light or in the Ulanzi app are picked up.
- The colour temperature range is taken from the light.
- Turning off is a single command now.

## 0.1.2

- First public release: HACS metadata, licence, documentation.

## 0.1.1

- Discovery by manufacturer id, because Home Assistant's passive scan often
  never sees the light's name.
- The Bluetooth address can be typed in when nothing is discovered.

## 0.1.0

- On/off, brightness and colour temperature over Bluetooth LE.
