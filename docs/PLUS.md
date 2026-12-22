# Blues Brothers CPC — Cartutx Universal 64 KiB ROM-first (`bluesb_plus.cpr`)

Aquest document descriu l'arquitectura nativa **64 KiB ROM-first**, les invariants de maquinari ASIC i el flux de compilació i verificació de la imatge de cartutx `bluesb_plus.cpr` (512 KiB, 32 slots × 16 KiB, format RIFF `AMS!`) compatible universalment amb:

- **Amstrad GX4000** (64 KiB RAM, control només per `Joy0`)
- **Amstrad CPC 464 Plus** (64 KiB RAM)
- **Amstrad CPC 6128 Plus** (128 KiB RAM, usant únicament els 64 KiB base)

Manté paritat 1:1 amb la jugabilitat DOS original i deixa `bluesb.dsk` completament intacte.

---

## 1. Arquitectura 64 KiB ROM-first (Sense paginació 128K `0x7FCx`)

Tot el codi específic Plus s'activa amb `-DPLUS_BUILD` sobre els fitxers compartits (`engine/front.c`, `src/main.c`, `src/render.c`, `src/moving.c`, `src/moving_bank.c`, `src/hud_bank.c`, `src/enemy.c`, `src/level_code.c`) i mòduls dedicats (`engine/*_plus.s`). No s'usa cap bit de paginació RAM 128K (`0x7FC1..0x7FC7`):

- **Upper ROM sempre activa (`0x7F84`)**: el codi i els recursos immutables (música, sprites, tiles, enemics, mòduls `FRONT_PLUS`, `HUD_BANK_P`, `BANK5_PLUS`, `LEVELCODE_PLUS`) s'executen i es llegeixen **directament des de la finestra Upper ROM `0xC000..0xFFFF`** seleccionant el slot del cartutx amb `OUT (0xDF00), 0x80 | slot`.
- **Mapa complet de 64 KiB de RAM base (`0x0000..0xFFFF`)**:

| Franja RAM | Ús en temps d'execució | Detalls |
| :--- | :--- | :--- |
| `0x0000..0x3FFF` | Nucli resident + pila | `GAME_PLUS.BIN` `_CODE` (`0x0100..0x365A`, 13.658 B; 422 B de marge), `_DATA` (`0x3800..0x3C37`, 1.067 B, inclou `_plus_stage` 256 B) i pila (`SP = 0x3FFE`, 967 B lliures). |
| `0x4000..0x7FFF` | RAM permanent 16 KiB + finestra ASIC | Ocultada temporalment per ASIC (`0x7FB8`) només en ràfegues curtes amb `DI`; `asic_exit` restaura `0x7FA0` sense tocar `0x7FCx`. |
| `0x4000..0x7444` | `MAPC + ROOMSC + TRIGC` (o `f_bg0`/`f_bg1` en `FRONT`) | Descomprimits des del slot ROM del nivell amb ZX0; màx. L5 arriba a `0x7444`. |
| `0x7480..0x74FF` | `_DATA` de `BANK5_PLUS` | Variables mutables de plataformes/cintes/actius (`0x7480..`). |
| `0x7500..0x757F` | `_DATA` de `hud_bank_plus` | Estat i layout del HUD (`0x7500..`, 53 B). |
| `0x7580..0x777F` | `_DATA` de `ENEMYCODE_PLUS` | Pool d'enemics i projectils (`0x7580..`, 424 B). |
| `0x7780..0x77FF` | `_DATA` de `LEVELCODE_PLUS` | Estat de maquinària/excepcions L1/L2/L5/L6 (`0x7780..`, 48 B). |
| `0x7800..0x7D7F` | `LC_BG_BASE` (1.408 B) / còpia `GAMEOVER` (1.360 B) | Fons d'elevadors/premses/bastides en format de **pàgina única Plus** (L1=560 B, L2=1.188 B, L5=1.056 B, L6=224 B) o staging del banner `GAME OVER` copiat des de ROM. |
| `0x7D80..0x7DFF` | `_DATA` de `FRONT_PLUS` | Estat de les pantalles front (`0x7D80..`, 16 B). |
| `0x7E80..0x7F79` | `PLY_AKG_ROM_Buffer` | Buffer RAM del reproductor AKG en mode ROM (`PLY_AKG_Rom = 1`, 250 B). |
| `0x8000..0xBFFF` | VRAM de camp de joc i pantalles `FRONT` | Mai solapada per ASIC ni Upper ROM (`CRTC R12 = 0x20`, `_g_vram_base_hi = 0x80`). |
| `0xC000..0xFFFF` | RAM base oculta (només escriptura CPU, lectura CRTC/ASIC) | **HUD Split-Screen** fix a `0xC000` (fila 0) i `0xC050` (fila 1), `SSA = 0x3000`; i **streams DMA SFX** copiats a `0xC100..0xC7FF` (fins a 1.792 B). |

---

## 2. Mapa dels 32 Slots ROM del cartutx (`.CPR` 512 KiB)

| Slots | Contingut i adreces a `0xC000..0xFFFF` |
| :--- | :--- |
| `0` | Arrencada freda: `plus_boot.s` (`0x0000`), `plus_tramp.s` (`0x0100`), `GAME_PLUS.BIN` (`0x0400`, copiat a `0x0100`). |
| `1` | `FRONT_PLUS.BIN` (`0xC000`), `DANCE20_P.BIN` (`0xCA00`), `MAPSTICK_P.BIN` (`0xF000`). |
| `2` | `FSPLASH_P.ZX0` (`0xC000`), `FSELECT_SCR_P.ZX0` (`0xD200`). |
| `3` | `FMAP_SCR_P.ZX0` (`0xC000`). |
| `4` | `JAKE_P.BIN` (`0xC000`), `ELWOOD_P.BIN` (`0xDC00`), `EXTRA_P.BIN` (`0xF800`: caixes, globus, paraigua, bombolla). |
| `5` (`ROM_SLOT_MUS0`) | `player_akg_rom` (`0xC000`), `HUD_BANK_P` (`0xD400`), `HUD_P.BIN` (`0xD800`), `SONG_INTRO` (`0xDC00`), `SONG_MAIN` (`0xE820`), `SONG_THEME1` (`0xEE80`). |
| `6` (`ROM_SLOT_MUS1`) | `player_akg_rom` (`0xC000`), `SONG_THEME2` (`0xDC00`). |
| `7..12` | `TILESETP0..5.BIN` (`0xC000`) dels nivells 1..6. |
| `13..18` | Per nivell: `ENEMYCODE_PLUS` (`0xC000`), `ENEMIP1..6` (`0xE000`), `s_spawn` (`0xF000`), `LEVELCODE_PLUS` (`0xF100`), maquinària `ELEV/PRESS/SCAFFOLD/LIFT6` (`0xF680`), `GAMEOVER_P` (`0xFA00`). |
| `19..24` | Per nivell: `BANK5_PLUS` (`0xC000`), `LEVELPARM` (`0xE000`), `PAL12` BG/SPR (`0xE0A0`/`0xE0C0`), punter `RTZX` (`0xE0E0`), `DOORS` (`0xE100`), `RESTORE` (`0xE180`), `ROOMRESTORE` (`0xE540`), `map_p.zx0` + `rt_p.zx0` (`0xE600`). |
| `29` (`ROM_SLOT_SFX`) | `SFX_P.BIN`: taula d'11 entrades (44 B) + seqüències DMA ASIC (copiat a RAM base `0xC100..0xC7FF` en arrencar). |
| `25..28`, `30..31` | **Slots lliures** (96 KiB disponibles; 30/32 slots usats, 339,0 KiB de dades reals). |

---

## 3. Arrencada freda i descompressió ROM -> RAM (`engine/plus_boot.s`, `engine/plus_tramp.s`, `engine/cpc_hardware_plus.s`)

1. **`engine/plus_boot.s` (`0x0000`)**: fa `di; im 1`, posa `SP = 0xBFF0`, copia `plus_tramp.bin` des del slot `0` cap a RAM `0xB000` i hi salta.
2. **`engine/plus_tramp.s` (`0xB000`)**:
   - Activa `0x7F84` (Upper ROM ON, Mode 0) i `0x7FC0` (una única escriptura inicial de reset del GA), silencia el PSG, inicialitza `CRTC` (`R12 = 0x20`, VRAM a `0x8000`) i desbloqueja l'**ASIC** enviant la seqüència de 17 bytes per `0xBC00`.
   - Neteja els 16 sprites, la paleta i els registres ASIC via `0x7FB8`/`0x7FA0`.
   - Copia únicament `GAME_PLUS.BIN` des de `slot 0:0xC400` cap a RAM `0x0100`, deixa seleccionat `ROM_SLOT_FRONT` (`0xDF00 = 0x81`, `0x7F84`) i salta a `GAME_START` amb `SP = 0x3FFE`.
3. **`engine/cpc_hardware_plus.s`**: implementa `bank_set` / `bank_restore` (via `0xDF00 = 0x80 | slot`), `call_banked` en Upper ROM i `_plus_rom_zx0` per descomprimir recursos ZX0 des del slot actiu cap a VRAM (`0x8000`) o RAM (`0x4000`).

---

## 4. Invariant de paginació ASIC i música AKG en ROM

- **ASIC (`engine/plus_asic.s`)**: quan `OUT (0x7F00), 0xB8` mapeja l'ASIC a `0x4000..0x7FFF`, `_plus_stage` (256 B) resideix dins del `_DATA` resident (`0x3800..0x3FFF`) i l'upload copia de ROM (`0xC000..0xFFFF`) cap a `_plus_stage` amb `EI` i tot seguit fa 16 ràfegues curtes de 16 B (`DI`) cap a la VRAM ASIC (`0x4000 + slot*256`). En sortir (`asic_exit`), es limita a `0x7FA0` sense tocar `0x7FCx`.
- **Música AKG en ROM (`engine/mus_plus.s` + `tools/akg_rasm2sdas.py`)**: usa `PLY_AKG_Rom = 1` amb buffer de 250 B a RAM (`0x7E80..0x7F79`). La ISR crida `_mus_play` preservant el slot ROM del nivell (`_g_bank`) mentre selecciona temporalment `_g_rom_mus_slot` (`5` o `6`).
- **Motor SFX per DMA ASIC (`tools/gen_plus_sfx.py` + `SFX_P.BIN` al Slot 29)**: 11 efectes 1:1 DOS generats com a seqüències DMA de 16 bits (`LOAD 0x0Rvv`, `PAUSE 0x1NNN`, `STOP 0x4020`) copiades a RAM base `0xC100..0xC7FF`. S'executen pel Canal 0 DMA cap al PSG Canal C, amb arbitratge a `PLY_AKG_Rom` (`0x7FF0` frames restants, `0x7FF1` bits de mescla R7) i ducking automàtic de `-3` passos als canals A i B.
- **Control GX4000 (`engine/front.c` + `src/main.c`)**: les pantalles `FRONT` accepten tant teclat (`Space`/`Enter`) com joystick (`Joy0_Fire1`/`Joy0_Fire2`, `Joy0_Left`/`Joy0_Right`).

---

## 5. Paletes de 12 bits, Sprites Maquinari, Split HUD i Soft Scroll

- **Paletes 12-bit**: `SPLASH_P`, `SELECT_P`, `MAP_P`, `HUD_P` i `LEVEL_BG_<n>` / `LEVEL_SPR_<n>` (4.096 colors DOS little-endian `(RB, 0G)`). Paleta del jugador bloquejada i coherent als 6 nivells, i colors de caixes unificats entre fons i sprite per nivell.
- **16 Sprites Maquinari**: `0..1` jugador (`JAKE_P`/`ELWOOD_P` al slot `4`, amb conversió 15 colors DOS, camisa/corbata ombrejada i mitjons blancs unificats), `2..3` objectes portats (`EXTRA_P`), `4..13` fins a 5 enemics visibles (`ENEMIP1..6` al slot `13+lvl`), `14` projectil, `15` bombolla sota l'aigua. Al nivell 1, `_plus_spr_upload` (`engine/plus_asic.s`) aplica en temps real la **màscara de reixat diamant 8×4** (`grate_diamond_lut: 0x22, 0x55, 0x55, 0x88, 0x88, 0x55, 0x55, 0x22`) amb fase horitzontal d'1 px (`rrc l`) i vertical de 8 files.
- **Split-Screen HUD (`engine/isr_plus.s`, `src/hud_bank.c`)**: el joc escriu el HUD a RAM base `0xC000`/`0xC050` (`SSA = 0x3000`, sota la Upper ROM) i la ISR dual `PRI = 158 <-> 178` alterna paleta HUD (`SSCR = 0`) i paleta de camp (`_g_plus_sscr`).
- **Soft Scroll Horitzontal (`SSCR 0x6804`)**: commit en dues fases (pre-pintat vertical amb `old_x4` abans del camp, espera `PRI = 178`, i commit atomic al blanking sobre VRAM `0x8000`) mantenint 40 columnes netes sense solapaments.

---

## 6. Compilació i verificació

```powershell
# Compilar només el cartutx universal 64K (GX4000 / CPC 464+ / CPC 6128+)
py -3 tools/build_plus.py

# Compilació conjunta (DSK clàssic + bluesb_plus.cpr)
py -3 tools/build.py --plus

# Verificació end-to-end a CPCSyntaxError (GX4000 64K, CPC 464 Plus 64K i CPC 6128 Plus)
py -3 tools/smoke_plus.py --model gx4000
py -3 tools/smoke_plus.py --model cpc464plus
py -3 tools/smoke_plus.py --model cpc6128plus

# Regressió de la imatge de disc clàssica
py -3 tools/smoke_test.py --dsk-only
```
