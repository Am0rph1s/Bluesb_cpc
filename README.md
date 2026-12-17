# The Blues Brothers — Port per a Amstrad CPC 6128 (Mode 0)

Reimplementació des de zero del clàssic **The Blues Brothers** (Titus Software, 1991) per a **Amstrad CPC 6128 (128 KB)**, en **Mode 0 (160×200, 16 colors)**.

El projecte substitueix la versió comercial històrica de CPC (Mode 1, 4 colors) per un motor que aprofita el maquinari: scroll CRTC per hardware, doble buffer circular a VRAM sense parpadeig, blitters de sprites en assemblador Z80 i física subpíxel fidel a la versió original de MS-DOS.

## Estat actual (16/12/2026)

**Prellançament jugable de principi a fi.** Inclou introducció, selecció de Jake o Elwood, mapa, sis nivells, final i música AKG. Tot cap en un disc de 180 KiB amb 24 fitxers i 3 KiB lliures.

La [referència tècnica final](docs/FINAL.md) descriu el motor, les decisions de disseny i les proves de la revisió `74f590c`. En joc, la pantalla de 160 × 176 píxels reserva 16 línies per al marcador. El motor arriba a 25 fps sense scroll i baixa quan el treball supera els 40 ms.

---

## Característiques principals

* **Mode 0 a 16 colors**: paleta per nivell, amb els colors de Jake/Elwood harmonitzats amb el fons, el HUD i els enemics.
* **Scroll circular CRTC per hardware**: registres R12/R13, anell de 2 KB, passos de 4 píxels (1 paraula CRTC).
* **Doble buffer flicker-free**: pàgines `0xC000` i `0x8000`, canvi a VBL.
* **Física 1:1 DOS**: velocitats subpíxel, inèrcia, gravetat, terra/sostre/parets, aigua, gel, rampes, caixes, globus, paraigües, ascensors i cintes.
* **Enemics i projectils**: broadphase ASM, llista compacta de candidats, cache ZX0 de 6 celes, flip Mode 0 inline i hit-box ASM.
* **HUD optimitzat**: còpia ràpida entre pàgines quan només canvia l'scroll; LDIR segmentat per al wrap; rebuild complet quan canvia el contingut.
* **Música AKG** a 50 Hz, ancorada a la ISR de 300 Hz, amb HOLD durant la càrrega FDC.
* **Carrega raw FDC** per sectors, sense AMSDOS al runtime.

---

## Els 6 nivells

1. **L1 — Magatzem (`magasin`)**: caixes, prestatgeries, gossos, ascensors magnètics i sales interiors. Completat i estable.
2. **L2 — Fàbrica (`ent`)**: premses hidràuliques, àcid, trampolins, aigua, rampes, gel i xemeneia.
3. **L3 — Presó (`prison`)**: reixes, cel·les, palanques, trampilles, rates i bazuka.
4. **L4 — Clavegueres (`egou`)**: natació, aigua tòxica, rates, aranya i peixos. S’han seleccionat els enemics per respectar el límit de 26 entrades.
5. **L5 — Ciutat (`ville`)**: teulades, bastides i enemics saltadors. Integrat.
6. **L6 — Concert**: escenari final, ascensors i seqüència endgame. Integrat.

---

## Arquitectura del disc

`bluesb.dsk` conté:

* `BLUESB.BIN`, `GAME.BIN`, `FDC.BIN`, `FRONT.BIN`.
* `FSPLASH.ZX0`, `MUSBANK.BIN`, `FSELECT.ZX0`, `FMAP.ZX0`.
* `JAKE.ZX0`, `ELWOOD.ZX0`.
* Per nivell: `LnWORLD.PAK` i `LnENEMI.ZX0`; `L3C1.PAK` i `L5C1.PAK` separats.

Els paquets es comprimeixen amb ZX0. El carregador FDC llegeix sectors directament i valida les CRCs abans de descomprimir. `LVLCHS` (862 B) és la taula mestra de sectors per nivell.

---

## Mapa de memòria

### Bloc 0 (resident, sempre mapejat)

| Rang | Contingut |
|---|---|
| `0x0038..` | ISR IM1 (300 Hz; música a 50 Hz) |
| `0x0100..0x372F` | Codi resident (`_CODE`), **13.872 B** |
| `0x3730..0x37FF` | Marge de codi de **208 B** |
| `0x3800..0x3D16` | Dades residents (`_DATA`), **1.303 B** |
| `0x3D17..0x3D1E` | `_INITIALIZED` i `_INITIALIZER`, 4 B cadascun |
| `0x3D80..0x3D8F` | Canari de pila de 8 paraules `0xAA55` |
| `0x3D90` fins a `SP=0x3FFE` | **622 B** de pila |

### Bancs commutats (`0x4000..0x7FFF`)

| Banc | Contingut principal |
|---|---|
| **C0/C1** | AKG `0x4000..0x4C00`; HUD `0x4C01..0x4FFF`; cançons `0x5000`; tires HUD; `LVLCHS=0x5D00`; codi de nivell; paràmetres `0x7680`; FDC `0x7800..0x7BFF`; còpia LVLCHS `0x7C00..0x7F5D` |
| **C4** | Frontend i, durant el joc, tileset descomprimit |
| **C5** | Mapa + sales + TRIG + codi de nivell; taula de salts a `0x7FE8` |
| **C6** | Blocs ZX0; `s_spawn=0x4B14`; cache 6×512 B a `0x4C00..0x57FF`; dades `0x5800..0x59FE` (511 B); codi `0x5A00..0x797C` (8.061 B); pool de fons `0x7A00..0x7FFF` |
| **C7** | Frames de Jake/Elwood, objectes i restore del jugador a `0x7E80` |

### VRAM

* Pàgina A: `0xC000..0xFFFF` (MA `0x3000`).
* Pàgina B: `0x8000..0xBFFF` (MA `0x2000`).
* Anell de 2 KB, 80 B per scanline; les scanlines d'una fila de caràcters es troben a passos de `0x800`.

---

## Rendiment i límit

El pacing va lligat a VBL, així que els fps es quantifiquen en `50/N`:

* **25 fps** (40 ms): quiet / 0-1 enemics sense scroll.
* **16,7 fps** (60 ms): 1-2 enemics + scroll.
* **12,5 fps** (80 ms): clústers de ~5 enemics.

Amb uns **45 ms de treball** durant l’scroll es perd el segon VBL. El fotograma es presenta als 60 ms. Per mantenir 25 fps cal estalviar uns 5 ms més un marge per a les variacions de càrrega.

---

## Compilació

Requisits: Windows, Python 3, SDCC 4.5.0, sdasz80 i .NET/C# per a l'accelerador ZX0 natiu.

```powershell
py -3 tools/build.py                 # Incremental, multipass
py -3 tools/build.py -f              # Rebuild complet
py -3 tools/smoke_test.py --dsk-only # Catàleg + CRCs del DSK
py -3 tools/smoke_test.py --boot-only# Arrencada real a ZEsarUX
py -3 tools/build.py --check         # Build + validació disc
py -3 tools/build.py --check-boot    # Build + disc + arrencada
```

La caché és per hash de contingut: un canvi de comentari també invalida la
recompilació. El ~7 s s'aplica a builds sense canvis de fonts.

### Regenerar un nivell

```powershell
py -3 tools/pack_level.py 0
py -3 tools/pack_level.py 1 --outdir obj/lvl1
py -3 tools/pack_level.py 2 --outdir obj/lvl2
py -3 tools/pack_level.py 3 --outdir obj/lvl3
```

---

## Verificació i depuració

* **ZEsarUX + ZRCP** (port 10000): control remot, tecles, memòria, breakpoints i captures. Les adreces s'envien en decimal. Veure [`docs/ZESARUX_ZRCP.md`](docs/ZESARUX_ZRCP.md).
* **CPCSyntaxError**: proves byte a byte de VRAM/fons i benchmarks deterministes via `tools/cpcse_dbg.py`.
* `py -3 tools/smoke_cpcse.py` compara el mapa amb la VRAM i comprova el moviment a L1 des del disc.
* **Tests sintètics**: broadphase (200/200), flip (36/36), hit-box (660/660), guard del jugador (32.768 inicis + 190/190 proves reals).
* **Auditoria de celes**: `py -3 tools/check_enemy_cells.py` després de modificar els generadors d'enemics.
* **QA per lots**: [`docs/QA_CPCSE.md`](docs/QA_CPCSE.md) i `py -3 tools/qa_capture.py <ID>` per reproduir, capturar i agrupar errors abans de compilar.

**Important**: `obj/bluesb.sym` és un artefacte de depuració i queda obsolet després de recompilar. Cal regenerar-lo del mapa i fer servir els anchors frescs.

---

## Estructura del codi

* `src/main.c`: bucle principal, física del jugador, càmera, càrrega i pacing.
* `src/render.c`: render de tiles/columnes/files i HUD wrapper.
* `src/moving.c`, `src/moving_bank.c`: conveyor, animacions, ascensors i lògica de nivell al C5.
* `src/enemy.c`, `engine/enemy_table.s`: enemics, projectils, cache, broadphase, hit-box i HUD copy al C6.
* `src/hud_bank.c`: HUD i GAME OVER al banc compartit.
* `engine/sprite.s`, `engine/tile_blit.s`, `engine/moving_blit.s`: blitters i guards de VRAM.
* `tools/build.py`: build multipass, empaquetat, ZX0, CRCs i verificacions.
* `tools/pack_level.py`: generació de paquets de nivell.
* `graphics_edit/`: assets editables i paletes.

---

## Documentació

* [Referència tècnica final](docs/FINAL.md) amb els assoliments, els límits i les proves del motor.
* [`docs/HANDOFF.md`](docs/HANDOFF.md): arquitectura i estat actual de referència.
* [`docs/CHANGELOG.md`](docs/CHANGELOG.md): historial de canvis i sessions.
* [`docs/PERF_REPORT_L1L2.md`](docs/PERF_REPORT_L1L2.md): mesures i anàlisi de rendiment.
* [`docs/ARQUITECTURA_25FPS.md`](docs/ARQUITECTURA_25FPS.md): pacing i doble buffer.
* [`docs/LEVEL_PACKAGE.md`](docs/LEVEL_PACKAGE.md) conserva la proposta inicial dels paquets.
* [`docs/OPTIMITZACIO_BUILD.md`](docs/OPTIMITZACIO_BUILD.md): build ràpid.
* [`docs/PLA_NIVELLS_UNIVERSAL.md`](docs/PLA_NIVELLS_UNIVERSAL.md): arquitectura multi-nivell.
* [`docs/DOS_CPC_COORDINATES.md`](docs/DOS_CPC_COORDINATES.md): conversió de coordenades.
* [`docs/AUDITORIA_PALETES.md`](docs/AUDITORIA_PALETES.md): paletes Mode 0.

---

## Límits i pendents

* El disc té **3 KiB lliures**. Queden **208 B** de codi resident i **131 B** de codi a C6 abans dels fons.
* L4 s’ha provat repetidament. S’han omès alguns enemics per respectar el límit de 26 entrades.
* La memòria cau de C6 admet sis cel·les. Si se’n necessiten més, augmenten les descompressions.
* Després de canviar el carregador, cal repetir també les transicions fins a L6 i el retorn al menú. La prova automàtica de L1 només cobreix l’arrencada, el mapa i el primer moviment.
