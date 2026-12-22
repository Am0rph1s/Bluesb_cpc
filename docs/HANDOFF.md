# Guia d'Arquitectura i Estat del Projecte — Blues Brothers CPC

> **Guia de manteniment** · 22/12/2026 · `plus` · [Arquitectura Plus / GX4000](PLUS.md)
> **Repo**: https://github.com/Am0rph1s/Bluesb_cpc
> **Target**: Amstrad GX4000 / CPC 464 Plus / CPC 6128 Plus (64 KiB RAM base ROM-first, ASIC, cartutx `.CPR` de 512 KiB), Z80 @ 4 MHz, SDCC 4.5.0 + sdasz80, build Python 3.
> Per al detall cronològic de sessions anteriors, consulta [`docs/CHANGELOG.md`](CHANGELOG.md).

---

## 1. Resum executiu

Port 1:1 del clàssic de Titus Software per a la gamma **Amstrad Plus** (**GX4000**, **CPC 464+** i **CPC 6128+**). El joc inclou **6 nivells**, selector de personatge/mapa, introducció, final, música AKG en ROM i **11 efectes de so 1:1 DOS per DMA ASIC**, tot en un **cartutx universal 64 KiB ROM-first (`bluesb_plus.cpr`, 512 KiB)**.

### Versió de llançament · `plus` (22/12/2026)

Cartutx verificat als tres models (`gx4000`, `cpc464plus`, `cpc6128plus`) mitjançant `tools/smoke_plus.py`. L'especificació completa d'arquitectura, slots ROM, paginació ASIC, split-screen `PRI`, soft scroll `SSCR` i DMA SFX es troba a [`docs/PLUS.md`](PLUS.md).

| Recurs | Ocupació | Marge |
|---|---|---|
| Cartutx `.CPR` (`bluesb_plus.cpr`) | 30/32 slots (339,0 KiB reals) | 96 KiB (slots 25..28, 30..31) |
| Codi resident (`_CODE`) | 13.658 B (`0x0100..0x365A`) | 422 B fins a `0x3800` |
| Dades residents (`_DATA`) | 1.067 B (`0x3800..0x3C37`) | 967 B de pila fins a `SP=0x3FFE` |

---

## 2. Rendiment i mesures històriques

### 2.1 Mesures controlades (26/11/2026, CPCSyntaxError + ZEsarUX)

| Escenari | fps | ms/frame |
|---|---:|---:|
| L1 quiet al spawn | **23,4** | 42,7 |
| L1 caminant, ruta `cam_x4=0..76` | **14,6** | 68,48 |
| Mateixa ruta abans de les optimitzacions ASM | 13,3 | 75,15 |

**Estalvi mitjà mesurat: 6,67 ms/frame.**

Microbenchmarks:
* broadphase ASM sense candidats: **0,73 ms**;
* flip Mode 0 inline: **18,33 → 14,33 ms**;
* HUD `hc_copy8` sense wrap: **4,20 ms**; amb wrap: **8,67 ms** (abans ~16 ms).

A/B controlat de 122 frames (`cam_x4=0..76`): checkpoint **13,739 fps** → guard ultra exacte + inline `calc_tile_hl` **13,754 fps**. Dins del soroll: cap regressió, guany ocult pel pacing VSYNC.

Hit-check d'enemics en ASM (C6): **660/660** casos sintètics i direcció de caixa `cvx±` correcta. A/B repetit **13,750 → 14,553 fps** (72,73 → 68,71 ms).

### 2.2 Cadència de presentació

* **25 fps** (40 ms): quiet / 0-1 enemics sense scroll.
* **16,7 fps** (60 ms): 1-2 enemics + scroll (cicle de treball 39/43/46 ms).
* **12,5 fps** (80 ms): clústers de ~5 enemics.

Amb uns **45 ms de treball** durant l’scroll es perd el segon VBL. El fotograma es presenta als 60 ms. Per mantenir 25 fps cal estalviar uns 5 ms més un marge per a les variacions de càrrega.

### 2.3 Mètode de mesura

`tools/cpcse_dbg.py` + anchors de fase amb `_g_ticks` a **300 Hz**. Entrada real: `key Space` (ZRCP) per menús; matriu **`0x3801`** (ha seguit `_DATA` a `0x3800`) + patch `0x177=C9` per conduir (restaurar `0x177=F3`). Detall al CHANGELOG (21/11/2026).

**Important**: `obj/bluesb.sym` és un artefacte de sessió i queda obsolet quan es recompila. Cal regenerar-lo del mapa i fer servir els anchors frescos.

---

## 3. Regles d'or

1. **Fidelitat 1:1 a DOS (prohibit inventar mecàniques)**: tota física, col·lisió, IA, animació i regla de nivell s'ha de contrastar amb [`tools/blues_dos/bb/`](../tools/blues_dos/bb/) (`level.c`, `objects.c`, `tiles.c`, `game.c`, `staticres.c`) i [`tools/blues_dos/ja/`](../tools/blues_dos/ja/).
2. **Coordenades DOS → CPC**: `cpc_x = (dos_x - w_dos/2)/2 = dos_x/2 - w_cpc/2`, `cpc_y = dos_y - h_dos`. Mai ajustar a ull. Veure [`docs/DOS_CPC_COORDINATES.md`](DOS_CPC_COORDINATES.md) i `tools/dos_coord_converter.py`.
3. **Pressupost resident**: `_CODE` fins `0x372F`, `_DATA` a `0x3800`, canari a `0x3D80`, pila fins `SP=0x3FFE`. La lògica específica de nivell ha d'anar als bancs superiors (`C1`, `C5`, `C6`), **mai** inflar el resident de `main.c`.
4. **Commutació de bancs (`0x7F00`)**: per cridar codi bancat que escriu a VRAM s'utilitza **`0xC0`**, mai `0xC1` (tapa la pantalla). **`0xC2` i `0xC3` prohibits** (`0xC2` penja; `0xC3` reinicia). El codi bancat no pot commutar bancs directament: fer servir `bc_a..bc_r` i els dispatchers de `engine/enemy_table.s`.
5. **MUSBANK, LVLCHS i FDC (crític)**:
   * `MUSBANK.BIN` (`C1:0x4000..0x4C00`) allotja `player_akg.bin` (`_akg_init=0x4009`, `_akg_play=0x40CE`, `_akg_stop=0x40BC`). **Mai** escriure-hi taules ni ampliar-ne els blocs AMSDOS reservats.
   * `LVLCHS` (**862 B**) resideix a `C1:0x5D00` i es copia a `C1:0x7C00..0x7F5D` en carregar el primer nivell. Pool: `WORLD` 56 B (28 sectors), `ENEMI` 40 B (20 sectors), `C1` 32 B per nivell.
   * La còpia mestra de `FDC.BIN` viu a `C1:0x7800..0x7BFF`. Cal preservar tant aquesta còpia com la taula de sectors durant totes les transicions.
6. **Límit `.PAK`**: màxim **28 sectors AMSDOS** = 14.336 B en disc (14.208 B de payload). El FDC llegeix a l'scratch `0x8320..0xBBFF` (14.560 B); passar-se desborda l'scratch.

---

## 4. Arquitectura de memòria actual

### 4.1 Bloc 0 (resident, sempre mapejat)

| Rang | Contingut |
|---|---|
| `0x0038..` | Vector ISR IM1 (300 Hz; música a 50 Hz) |
| `0x0100..0x372F` | Codi resident (`_CODE`), **13.872 B** |
| `0x3730..0x37FF` | Marge de codi de **208 B** |
| `0x3800..0x3D16` | Dades residents (`_DATA`), **1.303 B** |
| `0x3D17..0x3D1E` | `_INITIALIZED` i `_INITIALIZER`, 4 B cadascun |
| `0x3D80..0x3D8F` | Canari de pila de 8 paraules `0xAA55` |
| `0x3D90` fins a `SP=0x3FFE` | **622 B** de pila |

Resol les adreces de depuració a `obj/bluesb.map` després de cada compilació. Per validar l’entrada a L1 calen `_s_lv`, `_s_px8` i `_s_py8`.

### 4.2 Bancs commutats a `0x4000..0x7FFF`

| Banc | Layout actual | Funció |
|---|---|---|
| **C0 / C1** | AKG des de `0x4000`, HUD des de `0x4C01`, cançó i contingut variable des de `0x5000`, paràmetres a `0x7680`, FDC a `0x7800`, LVLCHS a `0x7C00` | Música, HUD, codi i càrrega |
| **C4** | FRONT i després tileset des de `0x4000` | Menús i gràfics del nivell |
| **C5** | Mapa, sales, TRIG, codi i taula de salts a `0x7FE8` | Plataformes i interaccions |
| **C6** | Memòria cau a `0x4C00..0x57FF`, dades a `0x5800..0x59FE`, codi L1 a `0x5A00..0x797C`, fons a `0x7A00..0x7FFF` | Enemics, projectils, col·lisions i còpia del HUD |
| **C7** | Frames de Jake/Elwood i objectes; restore del jugador a `0x7E80` (128 B) | Sprites del jugador, caixa/globus/paraigües, ascensors, LUT de flip. |

### 4.3 Doble buffer VRAM

* Pàgina A: `0xC000..0xFFFF` (CRTC MA `0x3000`).
* Pàgina B: `0x8000..0xBFFF` (CRTC MA `0x2000`).
* Anell de **2 KB** per scanline (`MA & 0x03FF`), 40 caràcters × 2 B = 80 B per scanline; les scanlines d'una fila de caràcters estan a passos de `0x800`.
* El camp visible són 20 files de nivell + 2 de HUD; R6=22. El scroll és per maquinari (R12/R13) i només es repinten les columnes/files que entren.

---

## 5. Pipeline de frame

1. **ISR IM1 a 300 Hz**: incrementa `_g_ticks`; cada 6 ticks crida `_mus_play` (50 Hz), amb HOLD durant el FDC.
2. **Pacing VSYNC**: el bucle espera el proper VBL; el ritme real dependeix del cost del frame (23,4 fps quiet, 14,6 fps caminant).
3. **Entrada i física**: subpíxels 1:1 DOS, gravetat, col·lisions de terra/sostre/parets, aigua/gel/rampes, caixes i objectes.
4. **Càmera i scroll**: `sync_backbuffer` repinta les columnes/files noves; `moving_draw_conveyor_tiles` i `world_flush_repaints` actualitzen tiles animats i canvis del mapa.
5. **HUD**: `hud_render` compara una signatura de 16 B per pàgina. Si només ha canviat `g_vram_start`, crida la còpia ràpida del HUD al banc C6 (slot 6, `_bc_b=0xA5`): buffer lineal de 80 B + LDIR segmentat per al wrap. Si canvia el contingut, fa el rebuild complet.
6. **Sprites i enemics**: el jugador es dibuixa a la pàgina oculta; els enemics fan broadphase ASM (26 candidats), llista compacta, flip Mode 0 inline i hit-box ASM. El pool de fons de C6 restaura els rectangles en ordre LIFO.
7. **Flip**: es commuta la pàgina visible i es reinicia el cicle.

### Hit-box ASM (C6)

`en2_hit_box` preserva exactament el filtre C: `dead`, peix decoratiu `kind 8`, X unsigned (`dx < xw`), Y signed i alçades per tipus. Els paràmetres van a scratch de CODE per no ampliar els 511 B de `_DATA` ni tocar `bc_*` (`bc_c` és la velocitat de la caixa).

**Correcció 27/11**: el filtre X tenia la comparació invertida (`jr nc` després de `cp l` amb `xw` a A) i provocava que Jake morís sense col·lisió real. Ara es compara `dx < xw` i es descarta `dx >= xw` (commit `7183cdc`). Validat: 15 s quiet + 10 s caminant sense mort; col·lisió real → vida 3→2.

---

## 6. Disc i carrega

El DSK conté **24 fitxers** i ocupa **177 de 180 blocs** comptant el directori.

* `BLUESB.BIN`, `GAME.BIN`, `FDC.BIN`, `FRONT.BIN`.
* `FSPLASH.ZX0`, `MUSBANK.BIN`, `FSELECT.ZX0`, `FMAP.ZX0`.
* `JAKE.ZX0`, `ELWOOD.ZX0`.
* Per nivell: `LnWORLD.PAK`, `LnENEMI.ZX0`; `L3C1.PAK`, `L5C1.PAK` separats.

Carrega raw FDC directa per sectors, sense AMSDOS al runtime. Els paquets es comprimeixen amb ZX0 i es verifiquen amb CRC abans de descomprimir. `LVLCHS` és la taula mestra de sectors per nivell.

---

## 7. Build i verificació

```powershell
py -3 tools/build.py                 # Build incremental (multipass)
py -3 tools/build.py -f              # Rebuild complet
py -3 tools/smoke_test.py --dsk-only # Catàleg + CRCs del DSK
py -3 tools/smoke_test.py --boot-only# Arrencada real a ZEsarUX
py -3 tools/build.py --check         # Build + validació DSK
py -3 tools/build.py --check-boot    # Build + DSK + arrencada
```

La caché és per **hash de contingut**: fins i tot un canvi de comentari invalida
la recompilació. El ~7 s s'aplica a builds sense canvis de fonts; un canvi de
codi/comentaris pot trigar diversos minuts.

### Regenerar paquets d'un nivell

```powershell
py -3 tools/pack_level.py 0
py -3 tools/pack_level.py 1 --outdir obj/lvl1
py -3 tools/pack_level.py 2 --outdir obj/lvl2
py -3 tools/pack_level.py 3 --outdir obj/lvl3
```

### Eines de depuració

* **ZEsarUX + ZRCP** (port 10000): `tools/zrcp.py`, `docs/ZESARUX_ZRCP.md`. Les adreces de `read-memory`/`write-memory` s'envien en **decimal** (`%d`), no en hex.
* **CPCSyntaxError** (`tools/CPCSyntaxError-win64-v0.22.0/`, integrat via `tools/cpcse_dbg.py`): proves byte a byte de VRAM/fons, breakpoints i benchmarks deterministes.
* **Auditoria de celes**: `py -3 tools/check_enemy_cells.py` després de tocar `gen_enemy_spawn.py` o `gen_enemy*_frames.py`.

### Flux de QA amb CPCSyntaxError

Executa `py -3 tools/smoke_cpcse.py` per comprovar el mapa i l’entrada a L1. Consulta el [protocol de regressió](QA_CPCSE.md).

Per validar la fidelitat 1:1 sense compilar per cada error, es segueix el flux
de [`docs/QA_CPCSE.md`](QA_CPCSE.md): l'usuari juga, l'assistent reprodueïx i
captura evidència amb `py -3 tools/qa_capture.py <ID>`, i els canvis s'agrupen
per lots. Només els blockers (crash, corrupció persistent, nivell impossible) es
corregeixen immediatament.

### Llavors per a `obj/` buit

`build.py` genera placeholders per a `disk_tables.h`, `crt_addrs.h`, `starter_tables.h`, `enemy_ext.s` i `bank_equ.s`. Recepta al CHANGELOG (19/11/2026).

**Atenció**: `gen_enemy4_frames.py` **no** reprodueix l'`ENEMI4.BIN` original (casament de paletes del 12/11 no reflectit al generador). Està blindat via `mark_fresh`; cal corregir el generador abans de buidar `obj/`.

---

## 8. Gràfics i paletes

Veure [`graphics_edit/README.md`](../graphics_edit/README.md) i [`docs/AUDITORIA_PALETES.md`](AUDITORIA_PALETES.md).

* Mode 0: 16 pens compartits simultàniament per jugador + HUD + tileset + enemics.
* Contracte d'identitat: pen `0` blanc, `1` pell, `4` blau marí, `11` negre, idèntics als 6 nivells.
* `palette.json` mana sobre `pack_level.py` en fer `import`; el PNG és l'art, però la paleta runtime és `LEVEL_PALETTES[nivell]` / `s_lv.palette`.
* `graphics_tool.py import` requantitza els PNG i pot repackar els 6 nivells; després cal `build.py --check`.

---

## 9. Pendents i límits coneguts

* El disc té **3 KiB lliures**. Queden **208 B** de codi resident i **131 B** de codi a C6 abans dels fons.
* L4 s’ha provat repetidament. S’han omès alguns enemics per respectar el límit de 26 entrades.
* La memòria cau de C6 admet sis cel·les. Si se’n necessiten més, augmenten les descompressions.
* Després de canviar el carregador, cal repetir també les transicions fins a L6 i el retorn al menú. La prova automàtica de L1 només cobreix l’arrencada, el mapa i el primer moviment.

---

## 10. Documents de suport

| Document | Contingut |
|---|---|
| [`docs/CHANGELOG.md`](CHANGELOG.md) | Registre cronològic de canvis i sessions |
| [`docs/PERF_REPORT_L1L2.md`](PERF_REPORT_L1L2.md) | Mesures i anàlisi de rendiment |
| [`docs/ARQUITECTURA_25FPS.md`](ARQUITECTURA_25FPS.md) | Disseny del pacing i doble buffer |
| [`docs/LEVEL_PACKAGE.md`](LEVEL_PACKAGE.md) | Format binari dels paquets `.PAK` / `.ZX0` |
| [`docs/OPTIMITZACIO_BUILD.md`](OPTIMITZACIO_BUILD.md) | Arquitectura del build ràpid |
| [`docs/PLA_NIVELLS_UNIVERSAL.md`](PLA_NIVELLS_UNIVERSAL.md) | Arquitectura multi-nivell |
| [`docs/DOS_CPC_COORDINATES.md`](DOS_CPC_COORDINATES.md) | Coordenades DOS ↔ CPC |
| [`docs/ZESARUX_ZRCP.md`](ZESARUX_ZRCP.md) | Depuració remota |
| [`docs/INFORME_GOAL_HUD_SCROLL.md`](INFORME_GOAL_HUD_SCROLL.md) | Historial del bug del HUD en scroll |
| [`docs/INFORME_GOAL_OPTIMITZACIO_L1L2.md`](INFORME_GOAL_OPTIMITZACIO_L1L2.md) | Historial de la primera optimització L1/L2 |
