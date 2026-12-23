# The Blues Brothers — Edició CPC Plus / GX4000 (`bluesb_plus.cpr`)

Reimplementació des de zero del clàssic **The Blues Brothers** (Titus Software, 1991) per a la gamma **Amstrad Plus** (**GX4000**, **CPC 464 Plus** i **CPC 6128 Plus**), en format cartutx natiu **64 KiB ROM-first (`bluesb_plus.cpr`, 512 KiB)**.

Aprofita el maquinari **ASIC** complet (paletes de 4.096 colors, 16 sprites per maquinari, Split-Screen per `PRI`, Soft Scroll horitzontal `SSCR` i efectes de so per DMA ASIC) mantenint fidelitat **1:1** amb la física, els 6 nivells i les mecàniques de la versió original de MS-DOS.

## Estat actual (22/12/2026 · branca `plus`)

**Versió de llançament completa de principi a fi** per a **GX4000 / CPC 464+ / CPC 6128+**: introducció, selecció de Jake o Elwood, mapa, sis nivells, concert final, música AKG en ROM i 11 efectes de so per DMA ASIC. Ocupa **30/32 slots** de 16 KiB del cartutx (339,0 KiB de dades reals; 2 slots buits de 32 KiB + espai restant).

La referència tècnica principal és [`docs/PLUS.md`](docs/PLUS.md).

---

## Característiques principals (Hardware ASIC)

* **Arquitectura universal 64 KiB ROM-first**: funciona idènticament a **GX4000 (64 KiB)**, **CPC 464+ (64 KiB)** i **CPC 6128+ (128 KiB)** sense paginació RAM 128K (`0x7FCx`). El codi i els recursos immutables s'executen directament des de la Upper ROM (`0xC000..0xFFFF`, `OUT (0xDF00), 0x80 | slot`).
* **Paletes 12-bit (4.096 colors)**: paletes separades per a fons, sprites i HUD, fidelitzades al MS-DOS original; paleta de Jake/Elwood bloquejada i coherent als 6 nivells i sense flaix en canviar de pantalla.
* **16 Sprites per Maquinari**: `0..1` jugador (`JAKE_P`/`ELWOOD_P` al slot 4), `2..3` objectes portats (`EXTRA_P`), `4..13` fins a 5 enemics visibles (`ENEMIP1..6`), `14` projectil i `15` bombolla sota l'aigua. Al nivell 1, `_plus_spr_upload` aplica en temps real la **màscara de reixat diamant 8×4** (`grate_diamond_lut` a `engine/plus_asic.s`).
* **Sprites 15 colors DOS i tilesets editats**: conversió smart-fit de Jake i Elwood amb camisa i corbata ombrejades, clatell coherent, mitjons blancs unificats, caixes de cada nivell amb paleta unificada, ball de selecció polit i tilesets millorats.
* **Split-Screen HUD + Soft Scroll**: marcador fix a `0xC000`/`0xC050` (`SSA = 0x3000`) commutat per `PRI = 158 <-> 178`, i scroll suau horitzontal (`SSCR 0x6804`) sense parpelleig.
* **Música AKG en ROM + Motor SFX per DMA ASIC**: reproductor `PLY_AKG_Rom` (slots 5 i 6) i **11 efectes de so 1:1 DOS** (`SFX_P.BIN` al slot 29) reproduïts pel Canal 0 DMA cap al PSG Canal C, amb arbitratge sobre la música i ducking (-3 passos) als canals A/B.
* **Física 1:1 DOS**: velocitats subpíxel, gravetat, terra/sostre/parets, aigua, gel, rampes, caixes, globus, paraigües, ascensors, premses, bastides i cintes.

---

## Mapa de memòria (64 KiB RAM base)

| Franja RAM | Contingut |
|---|---|
| `0x0038..` | Vector ISR IM1 (300 Hz; `PRI = 158 <-> 178` per Split-Screen HUD + música 50 Hz) |
| `0x0100..0x365A` | Codi resident (`_CODE`, **13.658 B**), marge de **422 B** fins a `_DATA` |
| `0x3800..0x3C37` | Dades residents (`_DATA`, **1.067 B**, inclou `_plus_stage` 256 B) |
| `0x3C38..0x3FFE` | Pila lliure (**967 B** fins a `SP = 0x3FFE`) |
| `0x4000..0x7FFF` | RAM permanent (`MAPC+ROOMSC+TRIGC` fins a `0x7444`, `_DATA` bancs `0x7480..0x77FF`, fons maquinària/GAMEOVER `0x7800..0x7D7F`, `FRONT_PLUS` `0x7D80`, `PLY_AKG_ROM_Buffer` `0x7E80`); ocultada només en ràfegues curtes `DI` per l'ASIC (`0x7FB8`/`0x7FA0`) |
| `0x8000..0xBFFF` | VRAM del camp de joc i pantalles `FRONT` (`R12 = 0x20`) |
| `0xC000..0xFFFF` | Lectura CPU: Upper ROM (`0xDF00`, 32 slots); Escriptura CPU / lectura CRTC: HUD Split-Screen (`0xC000`/`0xC050`) + streams DMA SFX (`0xC100..0xC7FF`) |

---

## Controls

| Acció | Teclat | Joystick (Port 0) |
|---|---|---|
| **Esquerra** *(joc i selecció)* | `Fletxa Esquerra` o `K` | Esquerra |
| **Dreta** *(joc i selecció)* | `Fletxa Dreta` o `L` | Dreta |
| **Amunt / Saltar / Escales / Nedar** | `Fletxa Amunt` o `Q` | Amunt |
| **Avall / Ajupir-se / Escales / Nedar** | `Fletxa Avall` o `A` | Avall |
| **Salt dedicat** | — | **Foc 2** |
| **Acció / Confirmar menú** | `Espai` | **Foc 1** *(i Foc 2 als menús)* |
| **Entrar per una porta** | `Espai` + `Fletxa Amunt` / `Q` | `Foc 1` + `Amunt` |
| **Pausa** | `P` *(botó físic PAUSE a GX4000)* | — |

---

## Compilació i verificació

Requisits: Windows, Python 3, SDCC 4.5.0, sdasz80 i .NET/C# per a l'accelerador ZX0 natiu.

```powershell
# Compilar el cartutx universal bluesb_plus.cpr (512 KiB)
py -3 tools/build_plus.py

# Regenerar recursos Plus (paletes, sprites, tilesets, SFX DMA)
py -3 tools/gen_plus_assets.py
py -3 tools/gen_plus_sfx.py

# Verificació end-to-end a CPCSyntaxError (GX4000, CPC 464+, CPC 6128+)
py -3 tools/smoke_plus.py --model gx4000
py -3 tools/smoke_plus.py --model cpc464plus
py -3 tools/smoke_plus.py --model cpc6128plus
```

---

## Estructura principal i documentació

* `engine/plus_boot.s`, `engine/plus_tramp.s`, `engine/cpc_hardware_plus.s`: arrencada freda, inicialització ASIC i commutació de slots ROM.
* `engine/plus_asic.s`, `engine/isr_plus.s`, `engine/sprite_plus.s`, `engine/tile_blit_plus.s`: sprites maquinari, màscara de reixat diamant 8×4, Split-Screen `PRI` i soft scroll `SSCR`.
* `engine/mus_plus.s`, `tools/gen_plus_sfx.py`: reproductor AKG en ROM i generador d'11 SFX DMA ASIC.
* `tools/gen_plus_assets.py`, `tools/build_plus.py`, `tools/smoke_plus.py`: generació d'assets 12-bit/4-bit, compilació del `.CPR` i verificació automàtica.
* [`docs/PLUS.md`](docs/PLUS.md): especificació tècnica completa de la versió Plus / GX4000.
* [`docs/HANDOFF.md`](docs/HANDOFF.md): guia d'arquitectura i estat actual.
* [`docs/CHANGELOG.md`](docs/CHANGELOG.md): historial cronològic de canvis.
* [`docs/DOS_CPC_COORDINATES.md`](docs/DOS_CPC_COORDINATES.md): conversió matemàtica de coordenades DOS ↔ CPC.
* [`docs/archive/`](docs/archive/): documents històrics de fases anteriors.
