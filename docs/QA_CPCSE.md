# QA CPCSE — fidelitat 1:1 DOS

> **Flux actiu de validació.** L'usuari juga amb CPCSyntaxError (CPCSE), reporta
> desviacions de comportament i l'assistent les reproduïx, les documenta i les
> agrupa per aplicar-les en un sol build.

## Regressió del mapa i de la càrrega de L1

Des de l’arrel, amb `bluesb.dsk`, els símbols de la mateixa compilació i `tools/CPCSyntaxError-win64-v0.22.0/cpcse.exe`, executa `py -3 tools/smoke_cpcse.py` sense l’opció `-O` de Python. El guió fa tres arrencades independents del disc.

| Prova | Condició per passar |
|---|---|
| `l1_map` | La pàgina a `0xC000` coincideix byte a byte amb `MAP.BIN` i la nota composta amb la màscara de `MAPSTICK.BIN`. |
| `l1_idle` | Després de la càrrega, la signatura és `0xB0`, l’índex de nivell és 0 i `y8 > 0`. |
| `l1_right` | Mateixes comprovacions i `x8` superior al repòs després de 32 fotogrames amb el joystick a la dreta. |

Conserva els fitxers `.bmp` i `.sna` d’`obj/` abans de repetir la prova si hi ha una fallada. Si apareixen columnes al costat de STORE, revisa [la ubicació de la nota i del buffer de sector](FINAL.md#del-disc-al-primer-moviment). La comparació de VRAM no comprova el color del marge ni els registres del CRTC. Revisa també la captura.

Per validar canvis al carregador, continua la partida per les transicions L1 → L6, comprova el final, torna al menú i inicia una altra partida. Anota per separat els passos comprovats.

## 1. Criteri de triatge

| Prioritat | Exemples | Acció |
|---|---|---|
| **Blocker** | Crash, reinici a BASIC, corrupció persistent, nivell impossible, so que penja | Fix immediat, amb build i prova puntual. |
| **Alta** | Mort falsa, col·lisió 1:1 incorrecta, enemy/projectil que no funciona, porta que no s'obre | Entra al proper lot. |
| **Mitjana** | Animació/timing/paleta/so lleugerament desviat, render ocasional | Entra al proper lot. |
| **Baixa** | Detall visual menor, comentari/documentació | Backlog, sense bloquejar el joc. |

## 2. Flux de treball

1. **L'usuari juga** al CPCSyntaxError i anota el fet quan passa.
2. **L'assistent reprodueïx** el mateix escenari (nivell, coordenades, entrada,
   frame) i captura evidència: screenshot, registres, memòria i símbols.
3. **Es documenta** l'entrada al backlog, amb la referència DOS i la causa
   probable (o `per investigar`).
4. **L'usuari continua testejant**; no es compila per cada hallazgo.
5. **Quan hi ha un lot**, es fan tots els canvis junts, es compila una sola vegada
   i es verifiquen tots els escenaris del lot.
6. **Tancament**: build + `smoke_test --dsk-only` + prova real a CPCSyntaxError i
   ZEsarUX + commit.

## 3. Com reportar un error

```text
ID: L1-003
Nivell / zona: L1, magatzem, col 84-86 / fila 36
Què passa: ...
Què hauria de passar (DOS): ...
Passos per reproduir: ...
Freqüència: sempre / 1 de cada N / només amb X
Evidència: scratch/qa/L1-003.png + L1-003.json
```

## 4. Captura automàtica d'evidència

Amb CPCSyntaxError en marxa i l'API al port 6128:

```powershell
py -3 tools/qa_capture.py L1-003 --note "el policia no gira a la paret"
```

El script:

* refresca `obj/bluesb.sym` des del build actual;
* captura PC/SP/registres, `status`, vides, mort, posició, càmera, velocitat,
  objecte portat, terra, `g_ticks` i fase del conveyor;
* desa `scratch/qa/<ID>.png` i `scratch/qa/<ID>.json`;
* imprimeix una fila Markdown per afegir al backlog.

Si el CPCSyntaxError no és al port 6128, es pot indicar `--port`.

## 5. Backlog històric

Les etiquetes de la taula descriuen el diagnòstic de cada sessió. A la versió de prellançament, l’autor ha validat L4 en diverses partides. Consulta [l’estat dels nivells](FINAL.md).

| ID | Nivell / zona | Símptoma | Comportament esperat / DOS | Evidència | Causa / fitxer | Estat |
|---|---|---|---|---|---|---|
| **L3-001** | L3 presó, checkpoint `(160,784)`, càmera `(20,88)` | En morir i reapareixer al checkpoint, Jake surt amb la meitat dreta dins la paret | El cos de 16 px no ha de solapar cap tile sòlid. DOS: `restart_xpos[4]=336`, `restart_ypos[4]=816` → CPC `(160,784)` | `scratch/qa/L3-001.png`, `L3-001_respawn.png`, `L3-001.json` | **Descartat com a error del port**: la conversió és correcta. El tile original 107 de `MAP2.BIN` a `(21,49)` té `type=1`, però els flags de paret del byte 1 de `TRIG2.BIN` són `0`; el DOS també col·loca el centre a 336 i no el corregeix amb velocitat zero (`level.c:1763-1839`). | **DESCARTAT** |
| **L3-002** | L3 presó, zona del checkpoint (`392,832`) | Falta un guardià amb escut | El DOS té 11 guardians `type 3`; el port n'hi mostra 10 | `obj/lvl2/enemy_spawn.h`, `scratch/qa/spawn_selection_results.json`, `spawn_L3_checkpoint_guard.png` | El generator descartava el slot 27 del checkpoint. Ara descarta el guardià redundant slot 2 de la zona inicial dreta i conserva totes les rates i el guardià del checkpoint. | **TANCADA** |
| **ALL-001** | Tots els nivells; mort en escala/a mig aire | Jake es queda com levitant i no acaba de caure/ballar abans del respawn | Si no mor a terra, ha de caure des d'on és i fer la dansa de mort; el DOS deixa anar l'estat d'agafar/escala | Report de l'usuari + `src/main.c:1338-1395` + `src/moving_bank.c:465-816`; `scratch/qa/batch_results.json`, `batch_ALL-001_death_fall.png` | En entrar en mort es neteja entrada/`s_vx`, però **no** `s_climb_prev`; `moving_bank_update` continua veient `s_climb_prev` i pot fixar `climbing=1`/`s_vy=0`. Correcció: `s_climb_prev=0`, `s_on_ground=0`, `s_ground_elevator=-1`. | **TANCADA** |
| **L3-003** | Habitacions de L3 | Els items no es recullen | Els items de les sales han de respondre com a L1 (vinils/instrument) | `ROOMS2.BIN`, `ROOMSC2.BIN`, `LEVELPARM2.BIN`, `tools/pack_level.py`; `scratch/qa/batch_results.json` | L3 usa el tile original **149** per a l'instrument (18 cops). Després de compactar és **141**, però `LEVELPARM2` anuncia **149**. El packer hardcodeja `remap[159]` per a L1..L4. Ara usa els IDs originals per nivell: 159/60/149/234/65. | **TANCADA** |
| **L3-004** | L3 presó, presidiari que llança la bola | La pilota no es veu i, a més, avança al doble de velocitat | `grab_type 12` → SQV 22, 32×7 DOS = 16×7 Mode 0; velocitat ±32; centre `enemic±16`, base `peus-3`; caixa DOS 24×20 (`level.c:1399-1403`, `staticres.c:962-970`) | `scratch/qa/L3-004_projectile_before.png`, `batch_L3-004_projectile_after.png`, `batch_L3-004_rocket_left.png`, `batch_results.json` | La cela 15 només tenia píxels a la meitat dreta i el blitter projectava 8 px des del byte 4. La velocitat mirava `sp->kind == 27` (impossible). Correcció: cela ampla, offset 0, velocitat 32, spawn convertit centre→vora (+/-8, `g_en_y+22`), caixa de col·lisió 24×20 i offset del coet girat a byte 0. | **TANCADA** |
| **HUD-001** | Tots els nivells; HUD a l'inici | Els instruments dels nivells anteriors surten gris | El DOS pinta tots els slots gris i després repinta en color els de `i < level`; si ja porta l'instrument actual, també `i == level` (`level.c:1096-1106`) | `scratch/qa/HUD-001.png`, `HUD-001.json`, `batch_HUD_L3.png`, `batch_results.json` | `moving_bank_init()` posa `g_has_instrument=0` a cada nivell (`moving_bank.c:114`) i `hud_render_b()` només pinta color si `i < g_has_instrument` (`hud_bank.c:244`). A L3 (`level_id=2`, `has_instrument=0`) perd els dos instruments anteriors. Correcció: `colored = has_instrument ? has_instrument : level_id`. | **TANCADA** |
| **ALL-002** | Tots els nivells; enemic que passa per damunt/sobre Jake | Quan un enemic quasi toca Jake, deixa una franja sense esborrar que parpalleja entre pàgines | El DOS neteja la capa de sprites cada frame (`level.c:2101`, `screen.c:22-25`); no hi ha restauració creuada de fons | `scratch/qa/ALL-002.png`, `ALL-002_real_overlap.png`, `ALL-002_real_reuse.png`, `ALL-002_repro.json` | `g_en_overlap` es calcula abans de moure l'enemic i només reflecteix el frame actual. El primer intent de flag històric + canvi d'ordre de draw es va revertir perquè tapava les reixes de foreground de L1 (`sprite_blit_player` aplica la màscara dins del blit del jugador). Cal una passada foreground posterior o una altra estratègia de restauració. | **DIAGNOSTICADA** |
| **L4-001** | L4, canonades `op4..op13` | El transport automàtic de canonades no funciona i algunes peces de sòl es travessen | DOS té una màquina d'estats `unk54/55/56` a `tiles.c:119-290` i moviment automàtic a `level.c:1181-1200` | Auditoria estàtica de `MAP3/TRIG3`, `tiles.c`, `level.c`, `moving_bank.c` i `tile_blit.s` | El port només reconeix `op17..19`; no implementa `op4..13`. A més, `is_floor_solid` no accepta `op8/9/11` com a terra. | **BLOCKER DIAGNOSTICAT** |
| **L4-002** | L4, aigua tipus 13/14/15 i rampes subaquàtiques | Superfície/fons i rampes es tracten com a aigua lliure; les rampes no s'executen | DOS: natació directa només 11/12 (`level.c:1512-1515`); 13 és terra/superfície (`op21`); 14/15 són rampes (`level.c:1455-1469`) | Auditoria estàtica de `moving_bank.c:567-624,709-753` i DOS | `is_water=(tt>=11&&tt<=15)` activa `climbing=2`; el bloc de rampes exigeix `!climbing`, per tant rampes 14/15 mai s'apliquen. | **BLOCKER DIAGNOSTICAT** |
| **L4-003** | L4, natació 11/12 | Velocitat horitzontal, acceleració, repòs i sortida de l'aigua difereixen | DOS: `xmaxvelocity=16`, `unk2D=1`, repòs amb enfonsament `+1`, pujada amb `yfriction=14` (`level.c:620-695,1228-1247,1512-1533`) | Auditoria estàtica | El port usa velocitats constants `±16`, `xmaxvelocity` aeri i un snap artificial de superfície. | **DIAGNOSTICADA** |
| **L4-004** | L4, peixos | Els peixos no segueixen `object_func_op15` | DOS gira amb tile tipus 12, `xmaxvelocity=32`, `yacc=yvelocity` (`objects.c:338-345`) | Auditoria estàtica de `enemy.c:460-477` | El port gira amb qualsevol tile diferent de 11, usa velocitat fixa i no conserva la física vertical DOS. | **DIAGNOSTICADA** |
| **L4-005** | L4, checkpoint | El checkpoint queda 2 px per damunt del terra DOS | DOS reinicia amb peus a Y=304; CPC `PH=30` | `pack_level.py:234-239`, `main.c:46` | `chk_py=304-32=272`; amb `PH=30` els peus queden a 302. | **DIAGNOSTICADA** |
| **L4-006** | L4, sales | Els tiles animats de les sales queden congelats | DOS actualitza tots els tiles visibles (`level.c:291-325`) | Auditoria estàtica de `pack_level.py` i `main.c` | Només es generen spans del mapa principal i no es crida l'actualització de tiles dins d'una sala. | **DIAGNOSTICADA** |

### Lot de novembre

Lot **L3-003, L3-004, HUD-001 i ALL-001** verificat amb CPCSyntaxError i
ZEsarUX; build + `smoke_test --dsk-only` + `smoke_test --boot-only` OK.
Selecció d'enemics **L3-002** i **L4** verificada per memòria i captures.
`ALL-002` queda fora després de detectar una regressió de les reixes de L1.
`L3-001` queda descartat. En aquella sessió es van assenyalar les canonades i les rampes subaquàtiques de L4 per a proves de joc.

## 6. Historial de bugs verificats

| ID | Problema | Causa | Correcció | Verificació |
|---|---|---|---|---|
| QA-001 | Jake moria sense col·lisió real | `en2_hit_box_fast` tenia el filtre X invertit (`xw` vs `dx`) | `7183cdc`: descarta `dx >= xw`, accepta `dx < xw` | 15 s quiet + 10 s caminant sense mort; col·lisió real → vida 3→2 |
| QA-002 | La fila inferior del HUD es corrompia amb l'scroll | El primer camí de còpia VRAM→VRAM no garantia la fila 21 | Revertit el camí ràpid; implementació actual amb scratch lineal + LDIR segmentat | Captures `fix_q` / `fix_w0..w5`: icones + logo correctes |
| L3-004 | Bola del presidiari invisible i velocitat ×2 | Cela a mitjan dret + blitter de 8 px; condició `sp->kind==27` impossible | Cela 15 de 16 px, offset 0, `kind` per velocitat, spawn/caixa DOS i flip del coet corregits | `kind=27`, `width=16`, `vx=32`, draw 8×7; hitbox 3→2 cors |
| L3-003 | Instrument de les sales de L3 no recollit | Packer assumia tile original 159 per a tots els nivells | IDs originals 159/60/149/234/65 | `tile_instr=141`, tile de sala 141 → `has_instrument=3` |
| HUD-001 | Instruments anteriors gris a L3 | HUD només mirava `g_has_instrument` | Fallback a `s_lv.level_id` quan no hi ha instrument | Captura L3 amb els dos slots anteriors en color |
| ALL-001 | Jake flotava en morir en escala | `s_climb_prev` sobrevivia a l'entrada en mort | Allibera climb/terra/ascensor en entrar en mort | `hearts=0`, `dying=63`, `climb=0`, `vy=16`, `py 82→98` |
| L3-002 | Guardià del checkpoint absent | Truncació per tipus deixava fora el slot 27 | Descartar el guardià redundant slot 2 | 10 guardians, 7 rates, checkpoint present |
| L4 selecció | Peixos grans i patruller redundant mal distribuïts | Prioritat automàtica per tipus | Fora slots 13/17/20/26; conservar 18/19/23/24/29 | Taula C6 i captura del peix de la piscina aïllada |

## 7. Definició de fet

Una entrada només es tanca quan:

* el comportament reproduït coincideix amb el codi DOS de referència;
* la captura abans/després és coherent;
* el build i el smoke test passen;
* el mateix escenari s'ha provat amb CPCSyntaxError i, si cal, ZEsarUX;
* el commit inclou la prova i la referència DOS.
