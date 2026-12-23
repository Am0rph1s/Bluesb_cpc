# Rendiment abans de publicar · Classic i Dandanator

## Resultats del codi integrat a classic-sfx

**Des de l’arrencada del DSK reconstruït, L1 passa de 12,84 a 13,59 fps (+5,8%).** Són 475 → 449 sincronismes en 122 intervals amb la dreta premuda. Amb el mateix estat inicial de RAM, s’obtenen 448 sincronismes. En arrencar de zero ha variat la fase del doble buffer. Després d’aparellar les pàgines per funció, els 32 KiB de vídeo coincideixen als intervals 44, 86 i 122 i al 80 en repòs.

S’han implementat les rajoles amb `INC L` i el filtre `en2_next_active` de C6. El marcador i el retall de sprites es mantenen com a la versió de control. C6 passa de 8.061 a 7.971 B de codi i deixa 221 B lliures. El resident es manté en 14.066 B.

La taula compara 122 intervals amb la dreta premuda des de cada estat original. En la segona passada s’han substituït la rutina de rajoles i el bloc complet de codi de C6 pels binaris nous de l’enllaçador. Així es conserva la fase de la càmera, els enemics i la música.

| Estat de partida | VBL abans → després | fps abans → després |
|---|---:|---:|
| Disc L1 | 475 → 448 | 12,84 → 13,62 |
| ROM Classic L1 | 467 → 443 | 13,06 → 13,77 |
| ROM Classic L2 | 430 → 414 | 14,19 → 14,73 |
| ROM Classic L3 | 413 → 400 | 14,77 → 15,25 |
| ROM Classic L4 | 455 → 455 | 13,41 → 13,41 |
| ROM Classic L5 | 497 → 479 | 12,27 → 12,73 |
| ROM Classic L6 | 388 → 382 | 15,72 → 15,97 |

A L4, amb dreta i amunt, s’han mesurat 399 → 389 VBL en 92 intervals. En repòs a L1 del disc, 184 → 178 en 80 intervals. Les dotze comparacions inclouen també L1 als intervals 44 i 86 i amb dreta i amunt. Als punts comprovats coincideixen els 32 KiB de vídeo, el jugador, la càmera i els 338 B de l’estat dels enemics. El filtre ha superat 2.700 consultes de prova en Z80.

Per reproduir la comparació cal conservar una captura anterior als canvis i compilar la versió nova. Per mesurar el disc actual directament, executeu la segona ordre.

```powershell
python tools/bench_release.py --sna obj/perf_release/boot.sna --compare-build
python tools/bench_release.py
```

## Estudi anterior a la integració

**A L1 es pot guanyar entre un 5,2% i un 6,5% de cadència mitjana** amb tres canvis locals. El guany més senzill és substituir 29 increments de 16 bits per increments de 8 bits al dibuix de rajoles. En el disc, això sol estalvia 10 sincronismes en 122 fotogrames. Per a una versió a punt de sortir, provaria primer aquest canvi aïllat. Mantindria la versió validada com a candidata de publicació.

Les xifres són de prototips temporals en RAM. Els fitxers de distribució i les fonts del motor es mantenen intactes. [Dades per fotograma](PERF_RELEASE.csv) · [Traça específica del desplaçament](PERF_RELEASE_SCROLL.csv) · [Eina de comparació](../tools/bench_release.py)

## Què s’ha mesurat

| Inici | Versió | SHA-256 del suport |
|---|---|---|
| `boot` | Disc local de Classic, `classic-sfx` a `72c562f` | `b526e8910076d8be03878eec843553a2e9c4808bfed6d915fcde033cdd83cf71` |
| `rom1` a `rom6` | ROM de la mateixa branca amb efectes de so | `0e370e0b5752b50beed95db30e0fd678977b0322eed4f311dec99de1a1b7f2be` |
| `old` | ROM del commit `c7b5190` de la branca `dandanator` | `e5503e43e1e4e0123f325fdec4a33a276add89745d91044ac31ff6e39e833dea` |

CPCSyntaxError 0.22.0 va arrencar el disc amb `RUN"BLUESB` fins a L1. Les dues ROM van arrencar en ZEsarUX 13 amb Dandanator Mini, sense disc. Es va comprovar el moviment a L1 en totes dues. Per arribar als altres nivells de la ROM actual es va activar `g_level_complete` des del depurador i es va passar pel mapa i la càrrega de cada nivell.

Per comparar el treball del Z80 amb el mateix emulador, les execucions de les ROM es van reprendre a CPCSyntaxError amb un SNA de 128 KiB. Es van transferir RAM i registres principals i alternatius des de ZEsarUX durant l’espera vertical, amb la capçalera de dispositius del disc. Aquesta transferència no conserva tota la fase del maquinari ni necessàriament la paleta. Les mesures comencen dins del nivell. No mesuren el temps de càrrega, la fidelitat de l’àudio ni el rendiment d’un cartutx físic.

**Cal comparar cada variant amb el seu propi control.** Les arrencades tenen fases d’animació i interrupció diferents. Una diferència petita entre els valors absoluts de les ROM i el disc no permet atribuir cap cost als efectes de so o al suport.

## Resultat principal

Des del mateix estat inicial de cada fila, s’ha mantingut la dreta durant 122 intervals del bucle de joc. `all` activa rajoles, filtre d’enemics i còpia del marcador. La columna VBL compta els sincronismes consumits. Els fps es calculen amb 50 Hz nominals.

| Escenari | VBL original → amb canvis | fps originals | fps amb canvis | Guany |
|---|---:|---:|---:|---:|
| L1 · Disc | 475 → 446 | 12,84 | 13,68 | 6,5% |
| L1 · ROM Classic | 467 → 441 | 13,06 | 13,83 | 5,9% |
| L1 · ROM Dandanator | 466 → 443 | 13,09 | 13,77 | 5,2% |
| L2 · ROM Classic | 430 → 416 | 14,19 | 14,66 | 3,4% |
| L3 · ROM Classic | 413 → 401 | 14,77 | 15,21 | 3,0% |
| L4 · ROM Classic | 455 → 455 | 13,41 | 13,41 | 0,0% |
| L5 · ROM Classic | 497 → 479 | 12,27 | 12,73 | 3,8% |
| L6 · ROM Classic | 388 → 381 | 15,72 | 16,01 | 1,8% |

La mateixa entrada recorre distàncies diferents segons el nivell. A L3 la càmera passa de 32 a 37. A L4 la dreta sola deixa la càmera a zero. En una altra prova de L4 amb dreta i amunt durant 92 intervals, la càmera arriba a 54 i el resultat passa de **11,53 a 11,89 fps**. Són mostres de l’inici de cada nivell. No representen una partida sencera.

En repòs durant 80 intervals a L1, el disc passa de 21,74 a 22,22 fps. Les dues ROM passen de 22,22 a 22,47. El disc original presenta 56 intervals de 40 ms i 24 de 60 ms. Es poden observar trams a 25 fps sense que la mitjana sostinguda sigui de 25.

## On es perd el temps

### Desplaçament horitzontal

En una passada independent, després de 12 fotogrames de vídeo i amb la dreta premuda durant 480, s’han seleccionat els 83 intervals que actualitzen la pàgina posterior fins a `cam_x4=76`. En 68 cal pintar dues columnes i en 15 només una. Cada pàgina acumula el desplaçament des de l’última vegada que es va dibuixar.

| Origen | fps originals → amb canvis | Mediana aproximada de treball |
|---|---:|---:|
| Disc | 12,17 → 12,93 | 70,8 → 66,9 ms |
| ROM Classic | 12,17 → 13,01 | 71,2 → 67,7 ms |
| ROM Dandanator | 12,17 → 12,89 | 70,9 → 67,2 ms |

Al disc, els intervals de 60 ms passen de 16 a 30. Els de 80 ms baixen de 45 a 36 i els de 100 ms o més, de 22 a 17. **Cap dels 83 intervals amb desplaçament entra en 40 ms** en aquesta ruta, tampoc amb els tres canvis. A les escenes on el treball dura 45 ms, 5 ms poden marcar la diferència. A la mediana d’aquesta ruta encara falten uns 27 ms després d’optimitzar.

La traça de desplaçament compta les iteracions del bucle d’espera del PPI amb un registre de 16 bits. L’estimació és `ticks × 3,328 ms − iteracions × 0,010 ms`. Inclou el cost de la sonda i les interrupcions que s’executen durant l’espera. El temps de treball és orientatiu. La prova principal conserva el bucle d’espera original.

### Mostreig de fases

Una passada addicional al disc marca les fases del bucle i compta interrupcions de 300 Hz. Sobre 2.964 mostres, 487 corresponen a l’espera. Les 2.477 restants es reparteixen així.

| Tram del bucle | Mostres | Part del treball mostrejat |
|---|---:|---:|
| Actualització d’enemics | 418 | 16,9% |
| Dibuix d’enemics | 510 | 20,6% |
| Altres actualitzacions, entrada, física i càmera | 342 | 13,8% |
| Restauració de fons | 221 | 8,9% |
| Sincronització del fons i vores | 265 | 10,7% |
| Cintes, repintats i preparació del marcador | 131 | 5,3% |
| Marcador | 249 | 10,1% |
| Animació i plataformes | 151 | 6,1% |
| Objectes, jugador i final del dibuix | 190 | 7,7% |

Els marcadors delimiten trams entre crides de [main.c](../src/main.c). Inclouen el codi intermedi. La interrupció està sincronitzada amb el vídeo i pot infrarepresentar rutines curtes a l’inici del fotograma. Els percentatges serveixen per prioritzar proves. **Els enemics sumen un 37,5% de les mostres de treball**. Reduir només el cost de les columnes deixa intacta bona part del problema.

## Quines optimitzacions valen la pena

Les files indiquen els VBL necessaris per als mateixos 122 intervals de L1. Una xifra més baixa implica menys temps. Els efectes no se sumen linealment perquè cada fotograma es presenta en un múltiple del període vertical.

| Variant | Disc | ROM Classic | ROM Dandanator |
|---|---:|---:|---:|
| Control `base` | 475 | 467 | 466 |
| Rajoles `tile` | 465 | 457 | 458 |
| Marcador `ldi` | 466 | 458 | 459 |
| Filtre d’enemics `filter` | 456 | 453 | 451 |
| Rajoles i marcador `both` | 459 | 453 | 446 |
| Rajoles i filtre `tilefilter` | 451 | 448 | 449 |
| Totes tres `all` | 446 | 441 | 443 |
| Només files transparents `trim` | 474 | 466 | 464 |
| Totes quatre `full` | 444 | 441 | 443 |

### 1. Rajoles · primer canvi que provaria

A [`_render_tile_fast_de`](../engine/tile_blit.s) els 29 `INC HL` de lectura de la font es poden convertir en `INC L` si la subcel·la no travessa una pàgina de 256 B. Les rajoles de 64 B comencen a múltiples de 64 i els desplaçaments inicials de les quatre subcel·les són 0, 2, 32 i 34. El byte més llunyà és `34 + 29 = 63`. Fins i tot la darrera rajola de la pàgina queda dins del límit. La instrucció ocupa el mateix espai. Cal mantenir la precondició d’alineació en tots els cridadors.

### 2. Filtre d’enemics · millor guany individual

A [`en2_update`](../src/enemy.c) es recorren 26 registres d’aparició. El codi generat per SDCC passa repetidament per variables locals relatives a IX. El prototip conserva el punter, el límit X i l’índex en registres mentre descarta entrades fora de rang. Conserva la comparació sense signe, els límits inclusius 300 i 3.600, l’ordre i el pas de 9 B d’aparició i 13 B d’estat.

El prototip substitueix 90 B de la compilació concreta. Per integrar-lo convé una rutina amb interfície explícita i proves de límits i índexs. Les adreces locals d’IX i els salts de la prova depenen del compilador. Un error aquí pot alterar l’activació d’enemics. La combinació amb rajoles ja recupera 24 dels 29 VBL guanyats al disc.

### 3. Marcador · estalvi modest amb cost de memòria

El camí sense retorn a l’inici de l’anell de [`hc_copy8`](../engine/enemy_table.s) pot copiar els 80 B de cada línia amb dues passades de 40 `LDI`. El cas que travessa el límit de l’anell manté la rutina original. El prototip reserva 84 B dels 131 que queden a C6. En queden 47 abans dels fons, amb un guany addicional de només cinc VBL al disc respecte de rajoles i filtre.

### 4. Files transparents · ajornaria el canvi

Es precalcula la primera fila amb píxels de cada cel·la i s’ajusten l’origen vertical, el recompte de files i la posició de dibuix després del retall. A L4 hi ha cel·les amb 24 files inicials buides. Amb dreta i amunt, les quatre millores passen de 399 a 383 VBL, davant dels 387 amb les tres principals. A L2, aplicat sol, el retall passa de 430 a 431 VBL. La combinació completa deixa **un sol byte** al final del codi de C6 i requereix 16 B de metadades dins la taula de cel·les. El marge és insuficient per recomanar-ho ara.

## Verificació i reproducció

S’han guardat 79 execucions de la prova principal, inclosos 22 controls. El registre llegeix `g_ticks` just després de l’espera, un cop per fotograma lògic. Cada diferència es calcula mòdul 256 i s’arrodoneix al múltiple de sis interrupcions més proper per comptar VBL. En reprendre alguns estats de ROM la primera diferència és d’11 o 17 ticks. El fitxer CSV inclou la seqüència de VBL per interval.

A cada final de prova s’han comparat `x8`, `y8`, càmera X/Y i els **32.768 B** de les dues pàgines de vídeo amb el control. També es comprova el canari. A L1, la comparació de les tres millores s’ha repetit als intervals 44, 86 i 122. La coincidència en aquests punts no exclou artefactes transitoris, diferències de so, problemes a les transicions o errors en altres rutes.

Des de l’arrel del projecte amb Python 3 i CPCSyntaxError 0.22.0 instal·lat a `tools/` es pot repetir la prova del disc. La segona ordre reutilitza una captura local de la ROM, si encara es conserva a `obj/`.

```powershell
python tools/bench_release.py --sna obj/perf_release/boot.sna --modes tile ldi filter both tilefilter all trim full
python tools/bench_release.py --sna obj/perf_release/rom4.sna --joy 9 --frames 92 --modes all full
```

El guió crea còpies temporals de l’estat i comprova les signatures del codi abans d’instrumentar-lo. Els SNA no es distribueixen amb l’informe. Per als altres nivells cal una captura equivalent en joc. El guió reprodueix la prova de cadència i les comparacions de vídeo. El mostreig de fases i la traça del PPI es van fer en passades independents.

**Decisió de publicació.** Amb la compilació examinada queden 14 B de codi resident abans de `0x3800` i 131 B a C6 abans de `0x7A00`. Mantindria el carregador, el doble buffer i la sincronització actuals. Si es vol afegir una millora abans de publicar, limitaria la primera prova a les rajoles i repetiria les càrregues, la sortida al menú, el desplaçament vertical i horitzontal, les sales i les reixes amb els dos personatges. El filtre d’enemics és el següent candidat per a una branca de proves.
