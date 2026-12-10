# Guia d'Arquitectura i Estat del Projecte — Blues Brothers CPC

> **Document de referència unificat** · **Branca**: `fix-c1-l3-unlock` · **Actualitzat**: 27/11/2026
> **Repo**: https://github.com/Am0rph1s/Bluesb_cpc
> **Target**: Amstrad CPC 6128 (128 KB), Z80 @ 4 MHz, Mode 0 (160×200, 16 colors), SDCC 4.5.0 + sdasz80, build Python 3, disc únic DSK de 180 KB.
> Per al detall cronològic de sessions anteriors, consulta [`docs/CHANGELOG.md`](CHANGELOG.md).

---

## 1. Resum executiu

Port 1:1 del clàssic de Titus Software per a CPC 6128. El joc inclou **6 nivells**, selector de personatge/mapa, introducció, final i banda sonora AKG, tot en un **sol disc de 180 KB**.

### Xifres clau (build actual)

| Concepte | Valor |
|---|---|
| Disc | **174 / 180 blocs de 1 KB** ocupats (6 KB lliures) |
| Resident `_CODE` | **13.880 B** (`0x0100..0x3738`), **200 B** de marge |
| Resident `_DATA` | **1.323 B** (`0x3800..0x3D2B`) |
| Canari / pila | canari a `0x3D80`; **622 B** de pila; watermark L1 **75-83 B** |
| Banc C6 | codi **8.191 B** (`0x5A00..0x79FF`), dades **511 B** (`0x5800..0x59FE`); 1 B abans del pool |
| L1 quiet | **23,4 fps** (42,7 ms/frame) |
| L1 caminant | **14,6 fps** (68,48 ms/frame), abans 13,3 fps |
| Build incremental | ~7 s amb caché SHA-256 + accelerador ZX0 natiu; rebuild complet més llarg |

### Estat per nivells

| Nivell | Nom DOS | Estat | Notes |
|---|---|---|---|
| **L1** | `magasin` | **Completat i estable** | Ascensors, cintes, peixeres, ocells, caixes/globus/paraigües, sales, clipping de reixa. |
| **L2** | `ent` | **En validació fina** | Premses hidràuliques, àcid, trampolins, aigua/dessaignament, rampes `op32..39`, gel, xemeneia, enemics/projectils. |
| **L3** | `prison` | **Integrat i jugable** | `L3WORLD.PAK` + `L3C1.PAK`, reixes `type 6`, palanques, trampilles, forats d'1 tile ajupit, bazuka `op3`. Projectil del presidiari i instrument de sala corregits. Pendents movers `type 5`/`23`. |
| **L4** | `egou` | **Primera passada / auditoria 27/11** | Art editat reimportat amb la paleta L4 (16 colors únics); animació dels discos `b4=83` desactivada (111 spans). Natació `tt==11/12`, 16 celes, rates/aranya/peixos. Selecció estratègica de 26 enemics. Blockers diagnoticats: canonades `op4..13` i tractament d'aigua/rampes `tt13..15`. |
| **L5** | `ville` | **Integrat** | `L5WORLD.PAK` + `L5C1.PAK`, bastides, paleta Mode 0 ajustada. |
| **L6** | `concert` | **Integrat** | 2 ascensors d'escenari, spans de focus, endgame `trigger_func_op40`. |

---

## 2. Rendiment actual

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

### 2.2 Sostre acceptat

* **25 fps** (40 ms): quiet / 0-1 enemics sense scroll.
* **16,7 fps** (60 ms): 1-2 enemics + scroll (cicle de treball 39/43/46 ms).
* **12,5 fps** (80 ms): clústers de ~5 enemics.

**25 fps en moviment amb enemics + scroll no són assolibles** amb el doble buffer actual: caldria baixar el frame de 60 a 40 ms (~20 ms) i els blits Mode 0 són al límit del Z80 (59 T/byte). L'única via seria Mode 1 (4 colors, meitat de bytes), un compromís visual. La single-buffer amb sync nova no arriba (F1: 73-83 ms de treball total).

### 2.3 Mètode de mesura

`tools/cpcse_dbg.py` + anchors de fase amb `_g_ticks` a **300 Hz**. Entrada real: `key Space` (ZRCP) per menús; matriu **`0x3801`** (ha seguit `_DATA` a `0x3800`) + patch `0x177=C9` per conduir (restaurar `0x177=F3`). Detall al CHANGELOG (21/11/2026).

**Important**: `obj/bluesb.sym` és un artefacte de sessió i queda obsolet quan es recompila. Cal regenerar-lo del mapa i fer servir els anchors frescos.

---

## 3. Regles d'or

1. **Fidelitat 1:1 a DOS (prohibit inventar mecàniques)**: tota física, col·lisió, IA, animació i regla de nivell s'ha de contrastar amb [`tools/blues_dos/bb/`](../tools/blues_dos/bb/) (`level.c`, `objects.c`, `tiles.c`, `game.c`, `staticres.c`) i [`tools/blues_dos/ja/`](../tools/blues_dos/ja/).
2. **Coordenades DOS → CPC**: `cpc_x = (dos_x - w_dos/2)/2 = dos_x/2 - w_cpc/2`, `cpc_y = dos_y - h_dos`. Mai ajustar a ull. Veure [`docs/DOS_CPC_COORDINATES.md`](DOS_CPC_COORDINATES.md) i `tools/dos_coord_converter.py`.
3. **Pressupost resident**: `_CODE` fins `0x3738`, `_DATA` a `0x3800`, canari a `0x3D80`, pila fins `SP=0x3FFE`. Tota lògica específica de nivell o no trivial ha d'anar als bancs superiors (`C1`, `C5`, `C6`), **mai** inflar el resident de `main.c`.
4. **Commutació de bancs (`0x7F00`)**: per cridar codi bancat que escriu a VRAM s'utilitza **`0xC0`**, mai `0xC1` (tapa la pantalla). **`0xC2` i `0xC3` prohibits** (`0xC2` penja; `0xC3` reinicia). El codi bancat no pot commutar bancs directament: fer servir `bc_a..bc_r` i els dispatchers de `engine/enemy_table.s`.
5. **MUSBANK, LVLCHS i FDC (crític)**:
   * `MUSBANK.BIN` (`C1:0x4000..0x4C00`) allotja `player_akg.bin` (`_akg_init=0x4009`, `_akg_play=0x40CE`, `_akg_stop=0x40BC`). **Mai** escriure-hi taules ni ampliar-ne els blocs AMSDOS reservats.
   * `LVLCHS` (**862 B**) resideix a `C1:0x5D00` i es copia a `C1:0x7C00..0x7F5E` en carregar el primer nivell. Pool: `WORLD` 56 B (28 sectors), `ENEMI` 40 B (20 sectors), `C1` 32 B per nivell.
   * La còpia mestra de `FDC.BIN` viu a `C1:0x7800..0x7BFF`; la zona `0x7C00..0x7FFF` és l'única lliure permanent de RAM 1.
6. **Límit `.PAK`**: màxim **28 sectors AMSDOS** = 14.336 B en disc (14.208 B de payload). El FDC llegeix a l'scratch `0x8320..0xBBFF` (14.560 B); passar-se desborda l'scratch.

---

## 4. Arquitectura de memòria actual

### 4.1 Bloc 0 (resident, sempre mapejat)

| Rang | Contingut |
|---|---|
| `0x0038..` | Vector ISR IM1 (300 Hz; música a 50 Hz) |
| `0x0100..0x3738` | `_CODE` resident: **13.880 B** |
| `0x3739..0x37FF` | Marge de codi: **200 B** |
| `0x3800..0x3D2B` | `_DATA` resident: **1.323 B** |
| `0x3D80..0x3D8F` | Canari de pila (`0x55AA` ×8) |
| `0x3D90..0x3FFE` | Pila Z80: **622 B**; watermark L1 **75-83 B** |

Adreces de depuració actuals (resoldre sempre del mapa): `_g_ticks=0x380C`, `_g_vram_base_hi=0x3829`, `_g_vram_start=0x382A`, `_g_lives_count=0x3BDF`, `_s_conveyor_phase=0x3BC1`, `_s_px8=0x3BE9`, `_s_py8=0x3BEB`, `_s_dying_timer=0x3C10`, `_s_lv=0x3C44`.

### 4.2 Bancs commutats a `0x4000..0x7FFF`

| Banc | Layout actual | Funció |
|---|---|---|
| **C0 / C1 (MUSBANK)** | AKG `0x4000..0x4C00`; HUD codi `0x4C01..0x4F6A` (873 B), dades `0x4FCB..0x4FFF` (53 B); cançó `0x5000`; tires HUD `0x5658` (L1, varia per nivell); `LVLCHS=0x5D00`; codi de nivell (L1 `0x5FE8`, L2 `0x63A8`, L5 `0x63F0`, L6 `0x6B58`); paràmetres `0x7680`; FDC `0x7800..0x7BFF`; còpia LVLCHS `0x7C00..0x7F5E` | Música, HUD, game over, portes, codi de nivell i carrega FDC. |
| **C4** | Frontend `0x4000..0x493C` (2.364 B), dades `0x49A0..0x49AF`; després, tileset del nivell descomprimit a `0x4000` | Introducció/selecció/mapa i tileset actiu. |
| **C5** | Mapa + sales + TRIG + codi. L1: codi `0x6C70..0x7F43` (4.819 B), dades `0x7F48..0x7F8B`, taula de salts `0x7FE8` | Física/triggers de nivell, conveyor, ascensors, excepcions. |
| **C6** | Blocs ZX0 `0x4040`; `s_spawn=0x4B14` (234 B); cache **6×512 B** a `0x4C00..0x57FF`; dades `0x5800..0x59FE` (511 B); codi `0x5A00..0x79FF` (8.191 B); pool de fons `0x7A00..0x7FFF` (6×256 B) | Enemics, projectils, broadphase, hit-box ASM, flip inline, còpia del HUD. |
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

El DSK conté **23 fitxers** i ocupa **174 de 180 blocs de 1 KB**:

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

1. **L4**: implementar/reproduir canonades `op4..13` i corregir aigua/rampes `tt13..15`; després QA de natació, peixos, portes i sales.
2. **L3**: movers `type 5`/`23` (`op4/op11` = ascensors).
3. **M1 v9 (repintat edge-only)**: no és al codi actual; seria la següent millora grossa de rendiment.
4. **Disc**: només queden ~6 KB lliures; qualsevol ampliació ha de compensar-se amb compressió o reorganització.
5. **Cache C6**: 6 slots; amb més de 6 celes simultànies hi ha thrash i es torna a descomprimir/girar.
6. **Mode 0**: el límit és el blit (59 T/byte). Per a 25 fps amb enemics + scroll caldria Mode 1 o una arquitectura diferent.
7. **C6 sense marge**: el codi acaba a `0x79FF` i el pool comença a `0x7A00`; qualsevol ampliacació requereix optimització o reallotjament.
7. **Documents històrics**: `ESTAT_L3_C1_C3.md`, `HANDOFF_SESSIO_42.md`, `BOOT_FAILURE_2026-10.md`, etc. són arxiu; la font de veritat és aquest document, `tools/build.py`, `obj/*.map` i el codi font.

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
