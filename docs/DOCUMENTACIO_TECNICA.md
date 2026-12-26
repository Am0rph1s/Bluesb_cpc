# Documentació Tècnica — The Blues Brothers (Amstrad CPC 6128)

> **Versió**: `master` (`48d2dbd`) · **Data**: 26 de desembre de 2026
> **Formats coberts**: Disc 3" (`bluesb.dsk`, 180 KiB) i Cartutx CPC Dandanator Mini (`bluesb_dandanator.rom`, 512 KiB)
> **Documents relacionats**: [`README.md`](../README.md) · [`FINAL.md`](FINAL.md) · [`HANDOFF.md`](HANDOFF.md) · [`DANDANATOR.md`](DANDANATOR.md) · [`PERF_RELEASE.md`](PERF_RELEASE.md)

---

## 1. Introducció i objectius del port

**The Blues Brothers CPC** és una reimplementació des de zero del clàssic de Titus Software (1991) per a **Amstrad CPC 6128 (128 KiB)** en **Mode 0 (160×200, 16 colors)**, substituint el port comercial original de CPC (Mode 1, 4 colors, sense scroll suau) per una arquitectura moderna que aprofita el maquinari del CPC 6128.

### Objectius tècnics
1. **Fidelitat 1:1 amb MS-DOS**: tota la física (velocitats subpíxel, inèrcia, gravetat), col·lisions (terra, sostre, parets, caixes, globus, paraigües, rampes, gel, aigua, molles), IA d'enemics, projectils i regles de nivell segueixen les fórmules del codi original de DOS (`tools/dos_level_tables.json` i referència DOS).
2. **Mode 0 a 16 colors amb scroll per maquinari**: ús dels registres `R12`/`R13` del CRTC 6845 sobre un anell circular de 2 KiB i doble buffer sense parpadeig a `0xC000` / `0x8000`.
3. **Joc complet en un sol suport**: introducció, selecció de personatge (Jake / Elwood), mapa de ciutat, **6 nivells complets** (incloent sales interiors secretes), banda sonora Arkos Tracker 3 (AKG) a 50 Hz i **11 efectes de so 1:1 DOS** per software.
4. **Build reproduïble i autosuficient**: qualsevol clon net de `master` compila des de zero sense fitxers previs a `obj/` ni dependències externes de DOS (`py -3 tools/build.py --check --dandanator`).

---

## 2. Arquitectura de memòria (128 KiB)

El Z80 només adreça 64 KiB simultàniament (`0x0000..0xFFFF`). El projecte manté el **Bloc 0** (`0x0000..0x3FFF`) sempre resident, utilitza la finestra **`0x4000..0x7FFF`** per commutar els bancs d'expansió dels 64 KiB alts mitjançant el Gate Array (`OUT (0x7F00), cfg`), i reserva **`0x8000..0xFFFF`** per a les dues pàgines de VRAM (i àrea temporal d'arrencada/càrrega).

```
0x0000 ┌──────────────────────────────────────────────────────────┐
       │ 0x0038: Vector ISR IM1 (300 Hz: VSYNC + música/SFX 50Hz) │
       │ 0x0100..0x381A: _CODE resident (14.106 B) [marge: 6 B]   │
       │ 0x3820..0x3D3A: _DATA resident (1.306 B) + INIT (8 B)    │
       │ 0x3D80..0x3D8F: Canari de pila (8 × 0xAA55)              │
       │ 0x3D90..0x3FFE: Pila (622 B útils; SP inicial = 0x3FFE)  │
0x4000 ├──────────────────────────────────────────────────────────┤
       │ FINESTRA COMMUTABLE (Gate Array 0x7F00):                 │
       │  • C0/C1: AKG + HUD + cançó + codi nivell + FDC + LVLCHS │
       │           + sfx_classic (0x7F5E..0x7FFF)                 │
       │  • C4: FRONT (menús) -> Tileset descomprimit (joc)       │
       │  • C5: Mapa + sales + TRIG + codi moviment (jump 0x7FE8) │
       │  • C6: Celes ZX0 + cache 6×512B + codi enemics + fons    │
       │  • C7: Frames Jake/Elwood (29×480B) + extra + restore    │
0x8000 ├──────────────────────────────────────────────────────────┤
       │ VRAM Pàgina B (0x8000..0xBFFF, CRTC MA 0x2000)           │
       │ (En càrrega FDC: FDC 0x8000..0x8311, scratch 0x8320..)   │
0xC000 ├──────────────────────────────────────────────────────────┤
       │ VRAM Pàgina A (0xC000..0xFFFF, CRTC MA 0x3000)           │
       │ (En arrencada: STARTER.BIN 0xC000..0xC712; Dandanator    │
       │  Zone 1 a 0xC000..0xFFFF durant lectures de Flash)       │
0xFFFF └──────────────────────────────────────────────────────────┘
```

### 2.1 Pressupostos exactes de memòria (`master` @ `48d2dbd`)

| Mòdul / Banc | Rang `_CODE` | Mida `_CODE` | Rang `_DATA` | Mida `_DATA` | Marge / Límits |
|---|---|---:|---|---:|---|
| **Bloc 0 (`GAME.BIN`)** | `0x0100..0x381A` | **14.106 B** | `0x3820..0x3D3A` | **1.306 B** | **6 B** fins a `_DATA`; **622 B** de pila útil sota canari (`0x3D80`) |
| **C1 · `player_akg.bin`** | `0x4000..0x4C04` | **3.076 B** | — | 0 B | Punts d'entrada fixos (`0x4009`, `0x40CE`, `0x40BC`) |
| **C1 · `hud_bank.bin`** | `0x4C05..0x4FB2` | **941 B** | `0x4FCB..0x5000` | **53 B** | Fins a `0x5000` (inici de cançó) |
| **C1 · `sfx_classic.bin`** | `0x7F5E..0x7FFF` | **161 B** | — | 0 B | **1 B** lliure (`162 B` reservats darrere `LVLCHS`) |
| **C1 · `LEVELCODE_0/1/4/5`** | `0x6018..0x6F3C` | **948–1.271 B** | `0x7700..0x7730` | **32–48 B** | Sempre `< 0x7680` (`LevelParams`) |
| **C4 · `FRONT.BIN`** | `0x4000..0x497B` | **2.427 B** | `0x49A0..0x49B0` | **16 B** | Només menús; en joc C4 allotja el tileset (fins a `14.976 B`) |
| **C5 · `BANK5_0..5`** | `0x5B96..0x7EDE` | **2.714–5.761 B** | `0x69D8..0x7F7D` | **69–74 B** | `16.384 B` complets per nivell amb taula de salts a `0x7FE8` |
| **C6 · `ENEMYCODE_0..5`** | `0x5A00..0x79F9` | **8.185 B** | `0x5800..0x59FF` | **511 B** | **7 B** fins al pool de fons (`0x7A00..0x7FFF`, `1.536 B`) |
| **C0 · `FDC.BIN`** | `0x8000..0x82F7` | **759 B** | `0x8300..0x8311` | **17 B** | Reubicat a `0x8000` per llegir; còpia mestra a `C1:0x7800..0x7BFF` |
| **C0 · `STARTER.BIN`** | `0xC000..0xC574` | **1.396 B** | `0xC700..0xC712` | **18 B** | Arrencada DSK; alliberat en entrar al joc |

### 2.2 Regles crítiques de commutació i ABI entre bancs

- **Configuracions permeses**: per executar codi bancat que escriu a VRAM (`0xC000..0xFFFF`) s'ha d'usar **`0xC0`** (no `0xC1`, que col·loca la pàgina del banc a `0xC000` tapant la pantalla). Les configuracions **`0xC2` i `0xC3` estan prohibides** (`0xC2` penja l'equip, `0xC3` reinicia).
- **Pas de paràmetres (`bc_a..bc_r`)**: el codi en bancs superiors mai commuta bancs directament. Els cridadors del resident invoquen `call_banked(bank, fn)` passant arguments via globals a `_DATA` (`bc_a..bc_e`) i rebent el retorn a `bc_r`.
- **Protecció permanent de C1**: `player_akg.bin` (`0x4000..0x4C04`), `FDC.BIN` (`0x7800..0x7BFF`), `LVLCHS` (`0x7C00..0x7F5D`) i `sfx_classic.bin` (`0x7F5E..0x7FFF`) són intocables durant tota la partida. `MUSBANK.BIN` reserva exactament `8.448 B` i no es pot expandir sense reajustar el layout.

---

## 3. Motor de vídeo Mode 0, scroll CRTC i VSYNC

### 3.1 Geometria Mode 0 i anell circular de VRAM
- Cada byte de VRAM conté **2 píxels** Mode 0 (bits entrellaçats: píxel esquerre a bits `7,3,5,1`; píxel dret a bits `6,2,4,0`).
- Una línia completa ocupa **80 bytes** (40 caràcters CRTC × 2 B). Les 8 scanlines d'una fila de caràcters són separades per `+0x0800`.
- L'àrea activa ocupa **22 files de caràcters** (`R6 = 22`):
  - **Files 0..19** (`160 × 160 px`): món del joc (`12.800 B` per pàgina).
  - **Files 20..21** (`160 × 16 px`): marcador HUD inferior (`1.280 B` per pàgina).
- Les dues pàgines (`0xC000` amb MA base `0x3000`, i `0x8000` amb MA base `0x2000`) funcionen com un **anell circular de 2 KiB** (`offset = (row * 40 + x4) & 0x03FF`). Desplaçar la càmera 4 píxels horitzontals (`1` paraula CRTC) o 8 píxels verticals només requereix actualitzar `R12`/`R13` i repintar les vores entrants a la pàgina oculta.

### 3.2 Sincronització i presentació a la ISR (`engine/isr.s`)
La interrupció IM1 a `0x0038` s'executa a **300 Hz** (6 interrupcions per fotograma PAL de 50 Hz):
- **`_g_irq_phase`**: es reinicia a `0` quan el PPI (`0xF5` bit 0) detecta el pols VSYNC, i s'incrementa a cada interrupció (`0..5`).
- **Presentació al VSYNC (`phase == 0`)**: el bucle principal publica la nova adreça CRTC amb `_frame_submit(ma)`. La ISR comprova que hagin passat com a mínim `10` ticks de 300 Hz des del darrer flip (límit màxim de **25 fps** = 2 VBLs = 40 ms) i executa `_crtc_set_display_start`, esborrant el flag pendent.
- **`_frame_wait` i `_frame_scan_controls`**: sincronitzen l'escriptura a la pàgina oculta i llegeixen el teclat/joystick just abans del següent VSYNC elegible, reduint el lag de resposta i evitant tearing.
- **Àudio determinista (`phase == 2`)**: quan `!_g_mus_hold && _g_mus_ready`, la ISR crida `_mus_play` exactament a **50 Hz**, independentment de si el joc corre a 25, 16,7 o 12,5 fps.

---

## 4. Pipeline de frame i optimitzacions Z80

### 4.1 Seqüència per fotograma (`src/main.c`)
1. **Controls i física del jugador**: lectura unificada de teclat/joystick i pas subpíxel (`SUB = 8`, `1/8 px`), gravetat, col·lisions, escales, ascensors/premses/bastides, caixes, globus i paraigües.
2. **Enemics i projectils (`C6`)**: actualització d'estats, IA 1:1 DOS, col·lisions jugador/enemic i caixa/enemic.
3. **Càmera i scroll**: càlcul de `g_cam_x4` / `g_cam_row`; `sync_backbuffer` repinta fins a 2 columnes o 4 files noves a la pàgina oculta, i `moving_draw_conveyor_tiles` + `world_flush_repaints` actualitzen tiles animats o modificats.
4. **Restauració de fons**: `carry_restore`, `sprite_restore_player` i `en2_restore_bg` (pila LIFO a `C6:0x7A00..0x7FFF`) netegen els sprites del frame anterior.
5. **HUD (`hud_render` / `hc_copy8`)**: cada pàgina guarda una signatura de 16 B de l'estat del marcador. Si només ha canviat `g_vram_start`, la rutina en ASM de C6 (`hc_copy8`) copia els bytes del marcador des de la pàgina visible cap a la pàgina oculta amb `LDIR` segmentat per gestionar el wrap de l'anell de 2 KiB; si canvia el contingut (vides, vinils, personatge o instrument), fa un rebuild complet via `hud_bank.c`.
6. **Dibuix d'objectes i sprites**: `moving_draw`, enemics (amb cache ZX0 de 6 celes a `C6:0x4C00..0x57FF` i flip horitzontal inline en ASM) i jugador/objecte portat (`C7`, amb màscara de reixes en primer pla via `_sprite_grate_box` a L1/L3).
7. **Publicació (`_frame_submit`)**: entrega el nou `MA` a la ISR per al proper VSYNC.

### 4.2 Optimitzacions Z80 integrades (`PERF_RELEASE.md` + `e274307`..`815bead`)
- **Blitter de rajoles (`engine/tile_blit.s`)**: les rajoles de 64 B s'alineen dins de pàgines de 256 B (`34 + 29 = 63 < 256`), permetent substituir `INC HL` per `INC L` (estalvi de 2 T-states per byte).
- **Filtre d'enemics en ASM (`en2_next_active` / `en2_build_visible` a `engine/enemy_table.s`)**: recorre les 26 entrades en registres sense passar per locals d'IX ni crides C per cada entrada inactiva.
- **Hot-paths d'enemics i probes**: `en2_hit_box_fast`, `tile_wall_probe`, `enemy_probe_turn` i `enemy_probe_floor` executats directament en ASM, a més de reduir la còpia del HUD durant l'scroll horitzontal.
- **Resultat mesurat**: L1 passa de **12,84 → 13,62 fps** en disc (`475 → 448` VBLs en 122 frames amb dreta premuda) i fins a **15,97 fps** a L6 en ROM; en repòs o sense scroll el motor sosté **25 fps** (40 ms).

---

## 5. Física 1:1 DOS, coordenades i els 6 nivells

### 5.1 Conversió de coordenades (`DOS_CPC_COORDINATES.md`)
A MS-DOS les coordenades d'entitats indiquen el **centre horitzontal** i la **base dels peus**. Al port de CPC indiquen la **cantonada superior esquerra** en píxels Mode 0 (on 1 píxel Mode 0 = 2 píxels DOS en X, i 1:1 en Y):

```text
cpc_x = (dos_x - w_dos / 2) / 2 = dos_x / 2 - w_cpc / 2
cpc_y = dos_y - h_dos
```

### 5.2 Regles destacades contrastades 1:1 amb DOS
- **Molles i llits (`src/main.c`)**: `trigger_func_op24` (`tiles.c:391-400`) aplica el rebot elàstic en aterrar (`s & 2`) i reprodueix `SFX_SPRING` (`SOUND_14`); el salt normal reprodueix `SFX_JUMP` (`_di == 10` és comprovació de sostre, mai de molla).
- **Caixes contra enemics (`src/enemy.c`, `src/main.c`)**: `level_obj_w[2] = 8` DOS px (4 Mode 0 px) i `level_obj_w[enemy] = 10` DOS px (5 Mode 0 px) donen la finestra `[cx - 13, cx + 6)` (amplada `19` Mode 0 px, alçada `16`). La col·lisió es comprova sobre la posició **ja dibuixada** abans d'avançar `s_carry_x += s_carry_vx`, garantint impacte visual i disparant `SFX_BONK` (`SOUND_11`).
- **Límit d'enemics (`ENEMY_N = 26`)**: `tools/gen_enemy_spawn.py` selecciona fins a 26 enemics actius per nivell a partir de `tools/dos_level_tables.json` (a L3 es descarta el guardià redundant i l'enemic de sala; a L4 es descarten 4 entrades secundàries conservant tots els peixos grans i el policia de la ruta secundària).

### 5.3 Resum dels 6 nivells

| Nivell | Nom DOS | Banc C1 extra | Mecàniques principals |
|---|---|---|---|
| **L1** | `magasin` | `LEVELCODE_0` (950 B) | Cintes transportadores, ascensors magnètics, caixes, globus, paraigües, reixes foreground, sales |
| **L2** | `ent` | `LEVELCODE_1` (985 B) | Premses hidràuliques, raigs d'àcid (`op 10`), trampolins, rampes diagonals (`op 32..39`), gel, xemeneia (`op 3`) |
| **L3** | `prison` | — (`has_code=0`) | Reixes, palanques i comportes (`b6` switches), trampilles, rates, bazuka i presidiari llançador |
| **L4** | `egou` | — | Natació, aigua tòxica, canonades bidireccionals (`op 4..13`), aranya vertical, peixos |
| **L5** | `ville` | `LEVELCODE_4` (1.271 B) | Teulades, bastides mòbils (`mover_half_width = 12`), enemics saltadors |
| **L6** | `concert` | `LEVELCODE_5` (948 B) | Dos ascensors d'escenari, focus animats, seqüència final |

---

## 6. Subsistema d'àudio (AKG 50 Hz + SFX per software)

- **Música (`tools/akg/PlayerAkg.asm` + `engine/mus.s`)**: reproductor Arkos Tracker 3 situat a `C1:0x4000..0x4C04`, amb 4 cançons (`intro`, `main`, `theme1`, `theme2`) carregades a `C1:0x5000`.
- **Motor SFX (`engine/sfx_classic.s` a `C1:0x7F5E..0x7FFF`, 161 B)**: enganxat dins el bucle del player just abans d'enviar els registres a l'AY-3-8912.
  - **11 efectes 1:1 DOS**: `SFX_JUMP` (0), `SFX_SPRING` (1), `SFX_BONK` (2), `SFX_GRAB` (3), `SFX_THROW` (4), `SFX_VINYL` (5), `SFX_BAD` (6), `SFX_HURT` (7), `SFX_POWERUP` (8), `SFX_COMPLETE` (9), `SFX_DOOR` (10).
  - **Arbitratge de Canal C + ducking**: quan `_g_sfx_req != 0`, el Canal C (registres `R4/5`, `R6`, `R7`, `R10`) passa a mans de l'efecte i els canals A i B (`R8`, `R9`) s'atenuen `-3` passos perquè els efectes destaquin sense distorsionar. Quan l'efecte acaba, la música recupera el Canal C netament al tick següent.
  - **Cost en resident**: 0 bytes addicionals de lògica a `_CODE` (només el byte `_g_sfx_req`).

---

## 7. Empaquetat binari (`.PAK`, `.ZX0`, `LVLCHS`)

- **`LevelParams` (78 B + 16 B paleta = 94 B a `C1:0x7680`)**: abstrau totes les dimensions del mapa/sales, tiles de vinil/instrument/buit, nombre de mecanismes, punts d'inici/checkpoint, límits de càmera i offsets de `ROOMS`/`DOORS`/`RESTORE`.
- **Format `.PAK` v1 (`tools/build.py`)**:
  - **Capçalera (16 B)**: màgic `0x42`, versió `1`, `level_id`, `flags` (bit 4 `0x10` = `C1` separat), mida total, nombre de seccions, reservat, `CRC16-CCITT` dels 10 primers bytes, 4 bytes de farciment.
  - **Descriptors (8 B/secció)**: banc destí, flag ZX0 (bit 0), adreça destí, offset al paquet, longitud comprimida.
- **Límit FDC i paquets separats**: l'scratch de lectura FDC a `0x8320..0xBBFF` admet fins a **28 sectors AMSDOS = 14.208 B útils**. Per això `L3` i `L5` separen la secció `C1` en `L3C1.PAK` i `L5C1.PAK`, i `L2..L5` usen compressió ZX0 òptima (`quick=False`) per ajustar-se amb marge.
- **`LVLCHS` (862 B)**: resideix a `MUSBANK.BIN` (`C1:0x5D00`) i es copia a `C1:0x7C00..0x7F5D` en carregar el primer nivell. Conté els descriptors pista/cara/sector (DSK) o slot/offset (Dandanator) de `WORLD` (56 B), `ENEMI` (40 B) i `C1` (32 B) per a tots 6 nivells.

---

## 8. Suports de distribució i arrencada

### 8.1 Disc 3" (`bluesb.dsk`, 194.816 B)
- **24 fitxers**, **175 blocs** de dades + **2 blocs** de directori = **177/180 blocs** (**3 KiB lliures**).
- **Arrencada**: AMSDOS carrega `BLUESB.BIN` (`STARTER.BIN`, 1.810 B) a `0x3000`, es reubica a `0xC000`, carrega `FDC.BIN`, `FRONT.BIN`, `FSPLASH.ZX0`, `MUSBANK.BIN` i `GAME.BIN` via lectura directa de sectors FDC (`engine/fdc.c` + `engine/assets_fdc.s`), instal·la la ISR, desa `FDC.BIN` a `C1:0x7800` i salta a `GAME_START`.
- **Verificació anti-desincronització**: `verify_starter_jump()` valida que el `CALL` del `STARTER.BIN` coincideix exactament amb `_start` de `obj/bluesb.map`.

### 8.2 Cartutx CPC Dandanator Mini (`bluesb_dandanator.rom`, 524.288 B)
- **12 de 32 slots** de 16 KiB usats (**320 KiB lliures**).
- **Arrencada freda (Slot 0)**: `ddn_boot.s` (`0x0000`, 20 B) copia `ddn_tramp.s` (`0x0100`, 343 B) a RAM `0xB000`, desactiva les zones Flash, inicialitza PPI/CRTC/GA/AY sense firmware, copia `GAME_DDN.BIN`, `DDN_LOADER.BIN` i `FRONT_DDN.BIN` mitjançant Zone 1 (`0xC000..0xFFFF`) i salta a `GAME_START`.
- **Paritat binària ("0 deriva")**: `ddn_disk_tables.h` i `ddn_front_tables.h` mantenen exactament les mateixes mides de taula que la versió DSK perquè `obj/dandanator/bluesb_ddn.map` tingui les mateixes adreces que `obj/bluesb.map`, reutilitzant tots els `.PAK` sense recompilar-los.
- **Guarda `0xFD 0xFD 0xFD`**: `tools/build_dandanator.py` verifica tots els binaris generats perquè cap seqüència accidental dades/codi dispari comandes Dandanator.

---

## 9. Gràfics, paletes Mode 0 i controls

### 9.1 Contracte de paletes i art editat
- Els 6 nivells defineixen una paleta de **16 colors Mode 0** (`LEVEL_PALETTES` a `tools/pack_level.py`) on els pens d'identitat del jugador i marcador són invariants: **pen 0 = blanc (`0x4B`)**, **pen 1 = pell (`0x47`)**, **pen 4 = blau marí (`0x44`)**, **pen 11 = negre (`0x54`)**.
- **Sprites editats**:
  - `assets/bbdata/PFRAMES.BIN` (`13.920 B`, 29 frames de 16×30): Jake Clàssic polida des d'Aseprite ([`jake_classic_aseprite.png`](../graphics_edit/player_jake/jake_classic_aseprite.png)).
  - `assets/bbdata/ELWOOD.BIN` (`13.920 B`, 29 frames de 16×30): Elwood Clàssic polida des d'Aseprite ([`elwood_classic_aseprite.png`](../graphics_edit/player_elwood/elwood_classic_aseprite.png)).
  - `assets/bbdata/ENEMI1..6.BIN` (`8.192 B` cadascun): blindats a Git com a entrades directes del build (no es regeneren automàticament amb la paleta de L1).
- **Cares del HUD (`tools/pack_level.py`)**: icones de `8 × 12` Mode 0 (`jake_ascii` amb somriure blanc i `elwood_ascii` amb barret estret, ulleres sota l'ala, patilla/orella i coll emmarcat).

### 9.2 Controls unificats (menús i joc)

| Acció | Teclat | Joystick (Port 0) |
|---|---|---|
| Esquerra / Dreta | `Fletxes` o `K` / `L` | Esquerra / Dreta |
| Amunt / Saltar / Escales / Nedar | `Fletxa Amunt` o `Q` | Amunt |
| Avall / Ajupir-se / Escales / Nedar | `Fletxa Avall` o `A` | Avall |
| Salt dedicat | — | **Foc 2** |
| Acció / Confirmar menú | `Espai` | **Foc 1** *(i Foc 2 als menús)* |
| Entrar per porta | `Espai` + `Amunt` / `Q` | `Foc 1` + `Amunt` |
| Pausa | `P` | — |

---

## 10. Cadena de compilació i verificació des de zero

### 10.1 Requisits i build autosuficient
- **Requisits**: Windows, Python 3, SDCC 4.5.0+ (a `C:\Program Files\SDCC\bin\` o al `PATH`), `sdasz80` i .NET/C# (per a l'accelerador ZX0 natiu).
- **Entrades completes a Git**: tots els 56 fitxers de `build_resource_paths()` (`assets/bbdata/*.BIN`, `SPRITE.SQV`, `.PALHW`, `.akg`, `PlayerAkg.asm` i `tools/dos_level_tables.json`) estan versionats al repositori.
- **Bootstrap del resident (`tools/build.py`)**: quan `obj/bluesb.map` no existeix (clon net), fa un enllaç inicial (`bootstrap=True`) amb `obj/resident_bootstrap.s` per obtenir el mapa de símbols del Bloc 0 i encadenar la compilació dels bancs.
- **Convergència multipass**: itera fins a 8 vegades propagant `disk_tables.h`, `front_tables.h`, `crt_addrs.h` i `starter_tables.h` fins que tots els CRCs i adreces convergeixen a 0 canvis.

### 10.2 Ordres de compilació i tests

```powershell
# Compilació completa des de zero + validació DSK + generació Dandanator ROM
py -3 tools/build.py --check --dandanator

# Verificació end-to-end de la ROM Dandanator a ZEsarUX 13.0 (Splash -> Select -> Map -> L1..L6)
py -3 tools/smoke_dandanator.py

# Verificació només del DSK (catàleg, sectors LVLCHS i CRCs)
py -3 tools/smoke_test.py --dsk-only

# Verificació VRAM + moviment a L1 amb CPCSyntaxError
py -3 tools/smoke_cpcse.py

# Benchmark de rendiment determinista
py -3 tools/bench_release.py
```

En clon net (`48d2dbd`), `py -3 tools/build.py --check --dandanator` genera idèntics byte a byte [`bluesb.dsk`](../bluesb.dsk) (`194.816 B`) i [`bluesb_dandanator.rom`](../bluesb_dandanator.rom) (`524.288 B`) deixant `git status` net.
