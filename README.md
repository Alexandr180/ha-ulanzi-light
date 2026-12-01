# Ulanzi Light for Home Assistant

Control Ulanzi Bluetooth video lights from Home Assistant, locally, without
the Ulanzi Connect app.

[Magyar leírás](README.hu.md)

## What it does

Each light becomes one `light` entity with:

- on / off
- brightness (1–100 %)
- colour temperature, 2700–6500 K
- effects: Flash, TV, Candle, Strobe 1–3
- real state: the light is asked for its state after every command and once
  a minute, so changes made on the light itself or in the Ulanzi app show up
  in Home Assistant

RGB and battery level are not supported yet.

## Supported lights

| Light | Status |
| --- | --- |
| VL-120Bi (120 W bi-colour COB, advertises as `Ulanzi light(XXXX)`) | Tested |
| VL-200Bi (200 W bi-colour COB) | Tested |
| VL-120C, EC65, AL60, AL120, L149 | Untested – same protocol according to [lctl](https://github.com/kevinlouie/lctl) |

If your light works (or does not), please open an issue with the model name.

## Requirements

- Home Assistant 2025.1 or newer (developed and tested on 2026.11)
- A working Bluetooth adapter or an ESPHome Bluetooth proxy **with active
  connections** within range of the light

## Installation

### HACS (recommended)

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Alexandr180&repository=ha-ulanzi-light&category=integration)

Or: HACS → search for **Ulanzi Light** → Download, then restart Home Assistant.

### Manual

Copy `custom_components/ulanzi_light` into your `config/custom_components`
folder and restart Home Assistant.

## Setup

1. Power the light on and **close the Ulanzi Connect app** – the light accepts
   only one Bluetooth connection at a time.
2. The light is normally discovered automatically. Otherwise go to
   **Settings → Devices & services → Add integration → Ulanzi Light**.
3. If no light is listed, type its Bluetooth address (`AA:BB:CC:DD:EE:FF`).
   You can find it under Settings → Devices & services → Bluetooth →
   advertisement monitor.

## Options

**Settings → Devices & services → Ulanzi Light → Configure** sets:

- **poll interval** — how often Home Assistant asks the light for its state
  (60 seconds by default). `0` turns the regular read off; the state is then
  only read after a command.
- **target brightness / target colour temperature** — optional
  **input_number** helpers that define where the **dawn** fade ends (1–100 %
  and 2700–6500 K). The value is read when the scene starts, so the helper
  can be changed between runs. A brightness or colour temperature given in
  the `ulanzi_light.dawn` service call itself wins over the helper; with no
  helper set dawn ends at 100 % / 4500 K.

## Scenes (dawn / dusk / plant)

Services for slow, lamp-friendly lighting ramps (each step is one BLE
command — 1 % of brightness / 100 K of colour temperature — so the lamp
does most of the fade itself):

- `ulanzi_light.dawn` — fade **up** from dim and warm to the target
  brightness/colour temperature (defaults: 100 % / 4500 K). If the light is
  off, it turns on at the first step.
- `ulanzi_light.dusk` — fade **down** to dim and warm, then switch off.
- `ulanzi_light.plant` — full brightness at the growth temperature
  (default 6500 K), or off with `enabled: false`.

Rules: `dawn` and `dusk` are mutually exclusive — starting one stops the
other; and any manual control of the light (switch, brightness, colour
temperature, or the `plant` service) stops a running scene.

Both ramp services accept `mode` (`fast` = 5 min, `slow` = 20 min) or an
explicit `seconds` value, and an optional `entity_id` to target one light —
omit it to use all Ulanzi lights in the house:

```yaml
script:
  wake_up:
    action:
      - service: ulanzi_light.dawn
        data:
          mode: slow
          brightness: 100
          color_temp_kelvin: 4500

  night:
    action:
      - service: ulanzi_light.dusk
        data:
          mode: fast

  plant_light:
    action:
      - service: ulanzi_light.plant
        data:
          enabled: true
```

## Вся функциональность — в карточке устройства

В карточке света лампы (дашборд или Настройки → Устройства и службы → Ulanzi)
видно и управляемо всё, что умеет лампа, без отдельного дашборда:

| Элемент управления | Что делает |
| --- | --- |
| Тумблер вкл/выкл | Включение/выключение |
| Слайдер «Яркость» | 1–100 % |
| Слайдер «Цветовая температура» | 2700–6500 K |
| **«Эффект» → `dawn` (рассвет)** | Плавное нарастание до 100 % / 4500 K за 5 минут (из выключенного — с 10 % / 2700 K) |
| **«Эффект» → `dusk` (закат)** | Плавное затухание до 8 % / 2700 K за 5 минут, затем выключение |

Эффекты `dawn` и `dusk` запускают те же сцены, что сервисы
`ulanzi_light.dawn/dusk` (режим fast, 5 минут), но прямо из карточки
устройства; встроенные эффекты самой лампы (Flash, TV, …) в списке эффектов
не показываются. Режим «Растения» — сервис `ulanzi_light.plant`
(кнопки в готовой карточке дашборда).

Правила работы сцен:
- **рассвет и закат взаимоисключающие** — запуск одного останавливает другой;
- любое **ручное управление** (тумблер вкл/выкл, яркость, цветовая
  температура, сервис «Растения») **останавливает запущенную сцену**;
- плавность гашения: шаг яркости **1 %**, шаг температуры **100 K** на
  каждом шаге.

Кнопки сцен (готовый файл
[`dashboard/ulanzi_scenes_card.yaml`](dashboard/ulanzi_scenes_card.yaml)) —
то же самое плюс настраиваемые целевые значения и длительность:

1. Создайте три помощника «Число» (Настройки → Устройства и службы →
   Создать помощник):

   | Идентификатор | Мин | Макс | Шаг | Стартовое |
   | --- | --- | --- | --- | --- |
   | `ulanzi_target_kelvin` | 2700 | 6500 | 50 | 4500 |
   | `ulanzi_target_brightness` | 1 | 100 | 1 | 100 |
   | `ulanzi_duration` | 10 | 3600 | 30 | 300 |

2. Дашборд → «Редактировать вкладку» → «Добавить карточку» →
   «Редактировать в YAML» → вставьте содержимое файла.

Кнопки без `entity_id` включают все Ulanzi-светильники; чтобы задеть один —
добавьте `entity_id` в `service_data`.

## Known limitations

- **One connection at a time.** While the Ulanzi app is connected, Home
  Assistant cannot reach the light, and the other way round. Home Assistant
  only holds the link for a few seconds at a time.
- **Short delay after a pause.** The light drops the Bluetooth link about ten
  seconds after connecting, so the first command after a pause takes a second
  or two while the integration reconnects.
- **State can lag** by the read interval (a minute by default) for changes
  made outside Home Assistant.
- **Lights that never answer** the status query keep working, with the state
  Home Assistant sent last (assumed state).

## Troubleshooting

Enable debug logging and attach the log to your issue:

```yaml
logger:
  logs:
    custom_components.ulanzi_light: debug
```

## Protocol

Service `FFF0`, write characteristic `FFF2`, notify characteristic `FFF1`.

| Command | Bytes |
| --- | --- |
| On | `FF A1 01 00 00 AA` |
| Off | `FF A1 01 01 01 AA` |
| Brightness (0–100) | `FF A2 01 LL LL AA` |
| Colour temperature (K, big-endian) | `FF A3 02 HH LL CS AA`, `CS = (HH + LL) & 0xFF` – also ends an effect |
| Effect | `FF A1 01 XX XX AA` – Flash `04`, TV `05`, Candle `06`, Strobe 1–3 `0C` `0D` `0E` |
| Status query | `FF A1 01 30 30 AA` |

The light answers a status query with a 20-byte notification:

`FF B1 10 | brightness | kelvin (2) | 4 unused | mode | power | min kelvin (2) | max kelvin (2) | 3 unused | checksum`

- `mode`: `02` for plain white light, otherwise the effect code
- `power`: `01` on, `00` off
- `checksum`: sum of the 16 bytes after `FF B1 10`, modulo 256

About three seconds after connecting the light also sends `BB B6` + 8 random
bytes + `FF`, and closes the link roughly seven seconds later. The Ulanzi app
presumably answers this; the integration does not, and reconnects instead.

## Credits

The command set was documented by Kevin Louie's
[lctl](https://github.com/kevinlouie/lctl) (MIT). This integration is an
independent implementation for Home Assistant; the status query and its
answer were worked out on a real light.

Forked and extended (dawn/dusk/plant scenes, VL-200Bi testing) from
[meszimark/ha-ulanzi-light](https://github.com/meszimark/ha-ulanzi-light)
by Mark Meszáros (MIT).

## Disclaimer

This is an unofficial, community project. It is not affiliated with or
endorsed by Ulanzi. "Ulanzi" is a trademark of its owner.

## License

[MIT](LICENSE)
