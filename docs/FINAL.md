# The Blues Brothers per a Amstrad CPC 6128
## Referència tècnica — Branca `master` (DSK + Dandanator Mini)

26 de desembre de 2026 · Branca `master` · Z80 a 4 MHz · 128 KiB de RAM · [Documentació Tècnica Unificada](DOCUMENTACIO_TECNICA.md)

**El joc es pot completar de principi a fi** tant en disc (`bluesb.dsk`, 180 KiB) com en cartutx **CPC Dandanator Mini** (`bluesb_dandanator.rom`, 512 KiB). La reimplementació del joc de Titus de 1991 inclou la introducció, la selecció de Jake o Elwood, el mapa, sis nivells, el concert final, la banda sonora AKG i **11 efectes de so 1:1 DOS** per software (`engine/sfx_classic.s` a 50 Hz amb arbitratge de Canal C i ducking). La verificació automatitzada amb `smoke_test.py --dsk-only` i `smoke_dandanator.py` valida el DSK i tots sis nivells a la ROM Dandanator, i qualsevol clon net de `master` compila des de zero sense dependències externes.

| Assoliment | Com s’ha aconseguit |
|---|---|
| Sis nivells en un sol disc de 180 KiB i en Dandanator 512 KiB | 24 fitxers, compressió ZX0 per seccions, 3 KiB lliures al DSK i 320 KiB lliures a la ROM |
| Desplaçament en Mode 0 amb 16 colors | El CRTC mou l’origen de la imatge i la ISR presenta al VSYNC. Sprites de Jake, Elwood, enemics i HUD polits i fidels a DOS |
| Música AKG a 50 Hz + 11 SFX 1:1 DOS | La ISR de 300 Hz marca el temps; `sfx_classic.s` a `C1:0x7F5E` fa arbitratge del Canal C i ducking -3 passos als canals A/B |
| Mecàniques diferents amb 14.106 B de codi resident | Els paquets instal·len gràfics, paràmetres i rutines a la finestra de memòria commutada |
| Detecció de regressions abans de començar a jugar | Una prova compara 16.384 bytes de vídeo i comprova que el jugador respon a l’entrada després de carregar. |

## Què aporta cada nivell

| Nivell | Referència DOS | Mecàniques que utilitza |
|---|---|---|
| 1 · Magatzem | `magasin` | Cintes transportadores, ascensors, peixeres i sales interiors |
| 2 · Fàbrica | `ent` | Premses, àcid, trampolins, rampes i gel |
| 3 · Presó | `prison` | Reixes, palanques, cel·les i trampilles |
| 4 · Clavegueres | `egou` | Natació i interacció amb rates, aranyes i peixos |
| 5 · Ciutat | `ville` | Teulades, bastides i plataformes amb una amplada pròpia |
| 6 · Concert | `concert` | Dos ascensors d’escenari, focus animats i activació del final |

La física parteix de les regles de DOS. El motor guarda la posició en vuitens de píxel (`SUB=8`) per acumular acceleracions i inèrcia. La conversió del centre dels peus a la cantonada superior esquerra del gràfic és `x = (dos_x − w_dos/2)/2`, `y = dos_y − h_dos`. El factor horitzontal reflecteix la resolució del Mode 0. Això permet contrastar punts de reaparició i col·lisions en un [sistema de coordenades comú](DOS_CPC_COORDINATES.md).

El límit de `ENEMY_N=26` obliga a seleccionar les aparicions. A L4 s’han omès alguns enemics deliberadament. Aquest límit és independent de les sis cel·les gràfiques que caben alhora a la memòria cau.

## Com es construeix un fotograma

Les pantalles de presentació fan 160 × 200 píxels. Durant la partida hi ha 160 × 160 píxels de joc i 16 línies de marcador. En Mode 0 cada byte representa dos píxels. Una línia ocupa 80 B i les vuit línies d’una fila de caràcters estan separades per passos de `0x800`.

1. **Recuperar el fons.** Mentre es mostra una pàgina, el motor restaura a l’altra els fragments de fons guardats abans de dibuixar els personatges.
2. **Actualitzar el món.** Es resolen entrada, moviment, col·lisions i canvis de rajoles. El filtre inicial dels enemics genera una llista compacta de candidats. La rutina Z80 `en2_hit_box` aplica després les dimensions i excepcions de cada tipus.
3. **Sincronitzar la càmera.** Els registres R12/R13 del CRTC desplacen l’inici de pantalla en passos d’una paraula, quatre píxels. Cada pàgina conserva el seu desplaçament anterior. En reutilitzar-la cal incorporar tot el moviment acumulat des de l’última vegada que es va mostrar. `sync_backbuffer` actualitza les files i columnes entrants i el motor repinta les rajoles modificades.
4. **Dibuixar personatges i marcador.** Els enemics reutilitzen cel·les descomprimides i el dibuix pot invertir-les horitzontalment sobre la marxa. Si només canvia la càmera, el motor copia el marcador entre pàgines amb instruccions `LDIR` segmentades quan travessa el final de l’anell de 2 KiB. Si canvien els indicadors, el reconstrueix.
5. **Presentar la pàgina.** Al sincronisme vertical es commuta entre `0x8000` i `0xC000`. Així s’oculta la restauració dels fons i el redibuix dels sprites.

El guany del desplaçament per maquinari és evitar moure a mà els **12.800 B** de l’àrea de joc cada vegada que avança la càmera. Encara cal mantenir coherents les dues pàgines, dibuixar les vores i recol·locar el marcador.

### Per què 45 ms es converteixen en 60 ms

A 50 Hz hi ha un sincronisme vertical cada 20 ms. El bucle limita la presentació a un màxim de 25 fps. La música rep una crida cada sis interrupcions de 300 Hz i es posa en pausa durant les operacions de càrrega que ho requereixen.

| Sincronismes consumits | Temps entre imatges | Cadència |
|---|---|---|
| 2 | 40 ms | 25 fps |
| 3 | 60 ms | 16,7 fps |
| 4 | 80 ms | 12,5 fps |

L’autor observa 25 fps sense desplaçament i uns 45 ms de treball amb desplaçament. Si el dibuix acaba al mil·lisegon 45, el sincronisme del 40 ja ha passat i en queden 15 d’espera. **El primer objectiu d’optimització és recuperar uns 5 ms de treball i deixar marge per als pics.** Un estalvi de 3 ms pot passar desapercebut si se segueix arribant tard.

Les mesures de rendiment detallades a [`PERF_RELEASE.md`](PERF_RELEASE.md) mostren la millora obtinguda amb les optimitzacions Z80 (rajoles `INC L`, filtre `en2_next_active`, hot-paths de sprites i còpia reduïda del HUD): L1 passa de **12,84 → 13,62 fps** en disc i de 13,06 → 13,77 fps en ROM (fins a **15,97 fps** a L6).

## Organització dels 128 KiB

El Z80 veu 64 KiB alhora. El bloc inferior manté el bucle comú, la pila i els serveis que han de continuar accessibles en canviar de banc. La finestra `0x4000..0x7FFF` dona accés a recursos diferents. Les adreces dels intervals següents inclouen els dos extrems.

| Configuració | Contingut i ús |
|---|---|
| C0/C1 | Reproductor AKG des de `0x4000`, HUD des de `0x4C05`, cançó i contingut variable des de `0x5000`, paràmetres a `0x7680`, còpia del controlador (`0x7800`), `LVLCHS` (`0x7C00`) i `sfx_classic` (`0x7F5E..0x7FFF`). Per escriure a la pantalla de `0xC000` cal tenir visible la pàgina correcta. |
| C4 | El menú FRONT cedeix el lloc a les rajoles del nivell. A L1, 234 rajoles de 64 B ocupen 14.976 B. |
| C5 | Mapa, sales, taules TRIG i rutines de moviment del nivell. La taula de salts a `0x7FE8` manté estables els punts d’entrada. |
| C6 | Enemics i projectils. Sis cel·les de 512 B a `0x4C00..0x57FF`, 511 B de dades a `0x5800..0x59FF`, codi des de `0x5A00` i sis fons de 256 B a `0x7A00..0x7FFF`. |
| C7 | Fotogrames del personatge triat, objectes i espai de restauració del jugador a `0x7E80`. |

### Marges de la revisió

| Zona | Ocupació | Límit següent |
|---|---|---|
| Codi resident | `0x0100..0x381A` · 14.106 B | 6 B fins a `_DATA = 0x3820` |
| Dades residents | `0x3820..0x3D3A` · 1.306 B | Dues seccions d’inicialització de 4 B fins a `0x3D42` |
| Canari i pila | Vuit paraules `0xAA55` a `0x3D80..0x3D8F` | 622 B de pila entre `0x3D90` i el valor inicial `SP=0x3FFE` |
| Codi C6 compartit | `0x5A00..0x79F9` · 8.185 B | 7 B fins a `0x7A00` |

Els marges pertanyen a regions independents. Una ampliació del codi resident no pot consumir directament els 131 B de C6. Cal tornar a consultar `obj/bluesb.map` i `obj/enemybank_0.map` després de cada enllaç.

## Paquets de nivell

El criteri de disseny és mantenir al resident els serveis comuns i portar les particularitats de cada nivell al seu paquet. Per exemple, el camp `mover_half_width` del byte 77 de `LevelParams` val 12 a L5 i 9 a la resta. El mateix codi calcula les col·lisions llegint aquest valor. L’estructura ocupa 78 B en lloc dels 93 anteriors. Els 16 bytes de paleta es copien directament a `0x76CE..0x76DD`.

* `LnWORLD.PAK` descriu el món. El bit `0x10` indica que cal carregar un paquet C1 addicional. El disc en conté dos, `L3C1.PAK` i `L5C1.PAK`.
* `LnENEMI.ZX0` també té estructura de paquet. El de L1 aporta el codi compartit de C6. Els altres nivells aprofiten aquest codi i hi instal·len les dades i cel·les pròpies.

### Format binari v1

Els enters de 16 bits es desen amb el byte menys significatiu primer. Els desplaçaments de la taula són relatius a l’inici de cada estructura.

| Estructura | Bytes | Contingut |
|---|---|---|
| Capçalera de 16 B | 0–3 | Signatura `0x42`, versió 1, índex de nivell des de zero i indicadors |
| | 4–9 | Mida total, nombre de seccions i camp reservat, tots de 16 bits |
| | 10–15 | CRC16-CCITT dels deu primers bytes i quatre bytes de farciment |
| Descriptor de 8 B per secció | 0–1 | Banc de destinació i indicadors de secció. El bit 0 activa ZX0 |
| | 2–7 | Adreça de destinació, desplaçament dins del paquet i longitud, tots de 16 bits |

[El generador](../tools/build.py) comprova que les seccions càpiguen dins la finestra i que els intervals d’un mateix banc no se solapin. [El carregador](../src/main.c) verifica el CRC de tot el contingut amb la taula de disc, amb un màxim de tres intents. Després comprova signatura i versió, selecciona el banc de cada descriptor, copia o descomprimeix la secció i restaura la configuració anterior.

## Del disc al primer moviment

El disc reserva 175 blocs d’1 KiB per als fitxers i dos per al directori. El firmware carrega `BLUESB.BIN` a `0x3000` i el programa d’arrencada es reubica a `0xC000`. A partir d’aquí el controlador FDC llegeix directament els sectors indicats per pista, cara i sector.

**Com sobreviu el carregador a una partida?** La pàgina oculta de vídeo serveix d’espai temporal durant la càrrega. Quan comença el joc, el dibuix pot sobreescriure-la sencera. Per poder llegir el nivell següent es conserven dues peces fora de la VRAM.

| Peça permanent | Origen | Destinació protegida |
|---|---|---|
| Controlador FDC de 785 B | C6 a `0x7000` durant l’arrencada | C1 a `0x7800..0x7BFF`. Es restaura a `0x8000..0x8310` per llegir. |
| Taula de sectors LVLCHS de 862 B | `MUSBANK.BIN` a `0x5D00` | C1 a `0x7C00..0x7F5D` abans de reutilitzar la zona original |

El paquet disposa de `0x8320..0xBBFF` (14.560 B). El límit de WORLD és inferior perquè la taula admet 28 sectors de 512 B. Un cop descomptats els 128 B de capçalera AMSDOS queden **14.208 B útils**. El buffer de sector ocupa `0xBC00..0xBDFF` i el controlador fa servir `0xBE00..0xBE0F`.

### La nota musical com a prova de regressió

La nota del mapa i el seu traç ocupen 1.184 B. L’antiga ubicació `0xB985..0xBE24` envaïa el buffer de sector i la zona de treball del controlador. Les columnes vermelles al costat de STORE eren el primer símptoma visible. La ubicació actual `0xB685..0xBB24` acaba abans del buffer. La prova reconstrueix el resultat esperat aplicant la màscara i la imatge de la nota sobre el mapa original.

## Verificació i reproducció

La cadena de compilació combina C amb SDCC, assemblador Z80 amb sdasz80 i eines Python per preparar els recursos, enllaçar els bancs i construir el disc. Des de l’arrel del repositori es poden executar aquestes comprovacions.

```powershell
py -3 tools/build.py --check --dandanator
py -3 tools/smoke_dandanator.py
py -3 tools/smoke_cpcse.py
```

| Prova amb CPCSyntaxError 0.22.0 | Resultat de referència |
|---|---|
| Mapa i nota | 16.384 bytes de VRAM coincidents |
| Arrencada de L1 en repòs | Signatura `0xB0`, nivell intern 0, `x8=192`, `y8=8848` |
| Arrencada independent amb 32 fotogrames cap a la dreta | `x8=582`, `y8=8848`. Avanç de 390 vuitens de píxel |

La prova comprova tant la càrrega com la resposta al comandament. Les transicions posteriors, el final i el retorn al menú no s’han tornat a verificar en aquesta bateria. El [protocol de QA](QA_CPCSE.md) explica com ampliar-la. La [guia de manteniment](HANDOFF.md) recull les regles per modificar els bancs i repetir les mesures.
