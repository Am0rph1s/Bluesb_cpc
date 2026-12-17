# Blues Brothers CPC — Versió CPC 6128 Plus Full ASIC (`.CPR` 512 KiB)

Aquest document descriu l'arquitectura, les invariants de maquinari ASIC i el flux de compilació i verificació de la imatge de cartutx `bluesb_plus.cpr` (512 KiB, 32 slots × 16 KiB, format RIFF `AMS!`) per a **Amstrad CPC 6128 Plus**, mantenint paritat 1:1 amb la jugabilitat DOS original i sense alterar `bluesb.dsk`.

## 1. Arquitectura d'arrencada i càrrega

Tot el codi específic de Plus s'activa amb `-DPLUS_BUILD` sobre els fitxers compartits (`engine/front.c`, `src/main.c`, `src/hud_bank.c`, `src/enemy.c`, `src/moving_bank.c`) i mòduls dedicats (`engine/plus_*.s`, `engine/*_plus.s`), mentre que la lògica física, col·lisions, nivells, ascensors, portes i enemics és idèntica al joc clàssic.

### Arrencada freda (`cb00` -> Trampolí `0xB000`)
En reiniciar un CPC 6128 Plus amb cartutx inserit, la Lower ROM (`cb00` a `0x0000..0x3FFF`) pren el control inicial:

1. **`engine/plus_boot.s` (`0x0000`, 20 B)**: executa `di; im 1`, posa `SP = 0xBFF0`, copia `plus_tramp.bin` des de `0x0100` cap a RAM central `0xB000` i hi salta sense commutar la configuració ROM des de dins del slot `cb00`.
2. **`engine/plus_tramp.s` (`0xB000`, 389 B)**:
   - Activa RAM central (`0x7FC0`) i deshabilita les ROMs internes en Mode 0 (`0x7F8C`).
   - Inicialitza vector `0x0038 = RET`, PPI 8255 (`0xF782`, `0xF600`), CRTC `R0..R13` estàndard (25 files, `R7 = 0x1E`), silencia el PSG AY-3-8912 i desbloqueja l'**ASIC** enviant la seqüència oficial de 17 bytes per `0xBC00`.
   - Mapeja temporalment la pàgina ASIC (`0x7FB8`) per netejar els 16 sprites (`0x6000..0x607F`), les 32 entrades de paleta (`0x6400..0x643F`) i els registres de control (`0x6800..0x6805`), i torna a desmapar (`0x7FA0`).
   - Transfereix des del cartutx via Upper ROM (`0xDF00 = 0x80 | slot`, `0x7F84`):
     - `GAME_PLUS.BIN` -> `C0:0x0100`
     - `PLUS_LOADER.BIN` -> `C6:0x7000`
     - `FRONT_PLUS.BIN` -> `C4:0x4000`
   - Restaura `C0`, neteja `_g_mus_hold`, situa `SP = 0x3FFE` i salta a `_start` (`GAME_START`).

### Carregador de cartutx (`engine/assets_plus.s` + `PLUS_LOADER.BIN`)
Substitueix `engine/assets_fdc.s` amb la mateixa ABI (`_assets_fdc_load_generic`) i descriptor de 3 bytes `[slot, off_lo, off_hi]` tant a `plus_disk_tables.h` / `plus_front_tables.h` com al pool `LVLCHS` de `MUSBANK_PLUS.BIN` (offset `0x1D00`). Llegeix per blocs des de la finestra Upper ROM (`0xC000..0xFFFF`) cap a qualsevol banc de RAM destí (`C0..C7`), protegint la música (`MUS_HOLD = 1`) en escriure a `0xC1` i actualitzant sempre `GBANK_ADDR` (`_g_bank`).

## 2. Invariant de paginació ASIC (`engine/plus_asic.s`)

En CPC Plus, `OUT (0x7F00), 0xB8` mapeja la pàgina de registres I/O de l'ASIC a `0x4000..0x7FFF`, **ocultant temporalment qualsevol banc de RAM (`C0..C7`)** en aquesta finestra:

- Totes les rutines d'accés ASIC (`plus_asic.s` i `isr_plus.s`) resideixen a `_CODE` (`0x0100..0x3FFF`).
- Les escriptures de registres curtes s'executen amb interrupcions deshabilitades (`di`).
- `_plus_spr_upload` desempaqueta, gira (H-flip), retalla i emmascara la reixa de L1 directament amb **interrupcions habilitades (`EI`)** cap al buffer central `PLUS_STAGE = 0xBA00..0xBAFF` (256 B) llegint del banc actiu (la `isr_plus.s` preserva `_g_bank`), i tot seguit copia els 256 bytes a la VRAM de sprites ASIC (`0x4000 + slot*256`) en 16 ràfegues curtes de 16 bytes (`16× LDI`, ~1,4 línies `DI` per ràfega) perquè la `PRI` no quedi mai endarrerida.
- Un cop acabada l'escriptura ASIC, sempre s'executa `0x7FA0` i es restaura el banc actiu `(_g_bank)` a `0x7F00` abans d'`ei`.

## 3. Paletes de 12 bits (4.096 colors DOS)

Generades per `tools/gen_plus_assets.py` a partir dels recursos originals DOS (`assets/bbdata/`) en format nadiu ASIC little-endian `(RB, 0G)` (`32 B` per BG/HUD i `30 B` pens `1..15` per als sprites HW):

- **Pantalles FRONT (`engine/front.c`)**: `SPLASH_P.PAL12`, `SELECT_P.PAL12` i `MAP_P.PAL12`. A `SELECT_P`, el focus groc/blau entre en Jake i l'Elwood es fa instantàniament actualitzant els pens `3, 10` i `2, 9` en 12 bits via `plus_set_pen12()`.
- **Nivells 1..6**: cada paquet `C1` inclou `LEVEL_BG_<n>.PAL12` a `C1:0x7780` (paleta de fons) i `LEVEL_SPR_<n>.PAL12` a `C1:0x77A0` (paleta compartida per als 16 sprites maquinari del personatge, objectes i enemics DOS en 15 colors).
- **HUD**: paleta independent `HUD_P.PAL12` carregada per `hud_init_b()` (`src/hud_bank.c`) i activada per raster a cada frame.

## 4. Assignació dels 16 Sprites Maquinari (`0x6000..0x607F` / `0x4000..0x4FFF`)

Cada sprite té amplada 16 px Mode 0 (`mag = 0x0D`: `X*4`, `Y*1`), clip vertical per files (sense lecturar fora de frame) i inversió horitzontal per software durant l'upload:

| Slots ASIC | Entitat | Origen |
| :--- | :--- | :--- |
| `0..1` | Jugador (Jake / Elwood, 16×30 px en dues meitats de 16 + 14 files) | `C7:0x4000` (`JAKE_P` / `ELWOOD_P`) |
| `2..3` | Objectes portats / llençats (caixa 16×16 a slot 2; globus 16×28 o paraigua 16×32 a slots `2..3`) | `C7:0x7A20` (`EXTRA_P.BIN`) |
| `4..13` | Fins a 5 enemics visibles simultanis (2 slots verticalment cadascun, `src/enemy.c`) | `C6:0x4000` (`ENEMIP1..6.BIN`) |
| `14` | Projectil d'enemic (ou, bala, plat, coet o bola L3) | `C6:0x4000` |
| `15` | Bombolla de respiració sota l'aigua (`src/moving_bank.c`) | `C7:0x7C80` (`EXTRA_P.BIN`) |

Al nivell 1, quan `g_grate_enable` està actiu, `_plus_spr_upload` emmascara les columnes corresponents als barrots verticals directament al buffer del sprite ASIC dels slots `0..1` i `2` sense tocar la VRAM de fons.

## 5. Split-Screen HUD i Raster IRQ (`engine/isr_plus.s`)

El joc renderitza un únic buffer de camp de joc a `0xC000` (sense doble buffer `0x8000`/`0xC000`), alliberant el rang `0x8000..0x809F` per al HUD estàtic:

- **`src/hud_bank.c`**: en `#ifdef PLUS_BUILD`, `hud_blit_columns()` escriu el HUD directament a `0x8000` (fila superior) i `0x8050` (fila inferior), amb recàlcul només quan canvia la signatura `hud_sig()`.
- **ASIC Split Screen (`0x6801..0x6803`)**: `SPLT = 159`, `SSA = 0x2000` (`0x8000`). Com que el `SPLT` recarrega `MA` sense reiniciar `RA`, el desplaçament vertical de càmera es manté alineat a caràcter (`g_cam_y_px = g_cam_row << 3`, `VSCR = 0`) perquè les 12 línies gràfiques del HUD (`scan = 162..173`) es vegin íntegres i sense retalls.
- **Raster ISR dual (`PRI = 158` <-> `178`)**:
  - **Mode FRONT (`_g_plus_hud_split == 0`)**: ISR estàndard a 300 Hz (`_g_ticks`, `_mus_play`).
  - **Fase 0 (`PRI = 158`)**: posa `SSCR = 0` (`0x6804`), neteja `pen 11` (`0x6416`) abans de copiar `_g_plus_hud_pal12` amb 32× `LDI` desenrotllats (`0x6400`), i programa `PRI = 178` amb marge segur abans de `SPLT = 159`.
  - **Fase 1 (`PRI = 178`)**: restaura `_g_plus_sscr` a `0x6804`, carrega `_g_plus_bg_pal12` a `0x6400`, reprograma `PRI = 158`, avança `_g_ticks += 6` (50 Hz) i crida `_mus_play`.

## 6. Soft Scroll Horitzontal (`SSCR 0x6804`) i Commit en Dues Fases (`PRI = 178`)

El registre `HSCR` de l'ASIC (`0x6804` bits `3..0`) desplaça la imatge CRTC cap a la **dreta** en passos de píxel Mode 2 (`4` per píxel Mode 0) i el bit 7 (`0x80`) estén la vora esquerra 1 caràcter per amagar la columna d'entrada:

- Al camp de joc (`!s_in_room`), el càlcul manté estrictament 40 columnes en VRAM (`g_cam_x4 .. g_cam_x4 + 39`) sense escriure mai la columna 40 (que al ring CRTC de pas 40 trepitjaria la columna 0 de la fila següent i causaria repeticions/desalineaments en tornar cap a l'esquerra):
  - `g_cam_x4 = (g_cam_x_px + 3) >> 2`
  - `h = (g_cam_x4 << 2) - g_cam_x_px` (`0..3`)
  - `SSCR = 0x80 | (h << 2)` i `g_vram_start = camera_ma(g_cam_x4, g_cam_row)` directament.
- A les habitacions (`s_in_room != 0`), `SSCR = 0` per mostrar els 40 caràcters complets.
- **Sincronització en dues fases (`src/main.c`)**:
  1. **Fase A (pre-pintat vertical fora de pantalla)**: abans d'esperar el final de camp, si `s_mn_move_y != 0`, `render_row()` repinta les files noves usant **`old_x4`** (no `g_cam_x4`) dins la franja fora de pantalla del ring CRTC (224 words lliures), evitant qualsevol solapament fins i tot en scroll diagonal.
  2. **Fase B (espera al final de camp visible)**: `plus_wait_frame_end()` espera l'increment de `g_ticks` disparat a `PRI = 178` (`isr_split_bg`), deixant ~114 línies de blanking abans de la línia 0 del frame següent.
  3. **Fase C (commit en blanking abans de scanline 0)**: aplica `crtc_set_display_start()`, `plus_set_scroll()`, `moving_restore()`, el repintat d'entrada horitzontal (`render_column()` col `38..39` o `0..1` segons `s_mn_move_x`, que també completa les cantonades diagonals), cintes, `world_flush_repaints()`, `moving_draw()` i tot seguit tots els sprites maquinari (`0..15`) i el HUD. Això elimina tant l'aparició de tiles anteriors a la columna 0/39 com el parpelleig de files superiors/inferiors en scroll vertical ràpid.
- Els sprites maquinari usen coordenades en píxels de món menys `g_cam_x_px`, quedant fixos al píxel sobre els tiles del terra en tots els passos `h = 0..3` tant cap a la dreta com cap a l'esquerra.

## 7. Compilació i verificació

```powershell
# Compilar només el cartutx CPC 6128 Plus (sobre assets ja generats)
py -3 tools/build_plus.py

# Compilació conjunta (DSK clàssic + bluesb_plus.cpr)
py -3 tools/build.py --plus

# Arrencada directa a CPCSyntaxError (CPC 6128 Plus)
tools\CPCSyntaxError-win64-v0.22.0\cpcse.exe -O system.model=3 --load bluesb_plus.cpr

# Verificació end-to-end automatitzada a CPCSyntaxError (Splash, Select Jake/Elwood, Map, HSCR, L1..L6)
py -3 tools/smoke_plus.py

# Regressió de la imatge de disc clàssica
py -3 tools/smoke_test.py --dsk-only
```
