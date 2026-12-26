# Blues Brothers CPC — Versió CPC Dandanator Mini (512 KiB ROM)

Aquest document descriu l'arquitectura, el mapa de memòria i el flux de compilació i verificació de la imatge ROM `bluesb_dandanator.rom` (512 KiB, 32 slots × 16 KiB) per a **CPC Dandanator Mini**.

## 1. Arquitectura d'arrencada i càrrega

La versió Dandanator reutilitza al 100% el codi resident (`GAME`), el codi en bancs (`C1`, `C4`, `C5`, `C6`, `C7`) i tots els paquets precompilats (`.PAK` / `.ZX0`) sense alterar la imatge de disc `bluesb.dsk`.

### Arrencada freda (Slot 0 -> Trampolí `0xB000`)
En reiniciar o encendre el CPC amb un cartutx Dandanator CPC, **Zone 0** mapeja automàticament l'**Slot 0** a `0x0000..0x3FFF` (substituint la ROM interna del sistema):

1. **`engine/ddn_boot.s` (`0x0000`, 20 B)**: desactiva interrupcions (`di; im 1`), situa `SP = 0xBFF0`, copia el trampolí des de Flash `0x0100` cap a RAM `0xB000` i hi salta (sense tocar el Gate Array abans de sortir de la Flash).
2. **`engine/ddn_tramp.s` (`0xB000`, 343 B)**:
   - Selecciona configuració de RAM `0xC0`, desactiva explícitament Zone 0 (`SLOTZONE0 = 0x20`) i Zone 1 (`SLOTZONE1 = 0x20`) i envia la comanda Dandanator `config_2 = 0x8B` (`bit7=1`, `bit6=0` immediat, `bit5=0` ordres habilitades, `bit3=1` Zone 1 a `0xC000`, `bit2=0` Zone 0 a `0x0000`, `bit1=1` Zone 1 desactivat, `bit0=1` Zone 0 desactivat). A partir d'aquí `0x0000..0x3FFF` és RAM pura del CPC.
   - Inicialitza el maquinari mínim sense firmware: vector `0x0038 = RET`, PPI 8255 (`0xF782`, `0xF600`), Gate Array mode 0 (`0x7F8C`) i tintes negres (`0x54`), CRTC 6845 (`R0..R13` estàndard 25 files) i silenciament de l'AY-3-8912 (`R7=0x3F`, `R8..R10=0x00`).
   - Copia mitjançant Zone 1 (`0xC000..0xFFFF`):
     - `GAME_DDN.BIN` -> `C0:0x0100`
     - `DDN_LOADER.BIN` -> `C6:0x7000`
     - `FRONT_DDN.BIN` -> `C4:0x4000`
   - Restaura `C0`, neteja `MUS_HOLD_ADDR`, situa `SP = 0x3FFE` i salta a `GAME_START`.

### Carregador Flash (`engine/assets_ddn.s` + `DDN_LOADER.BIN`)
Substitueix `engine/assets_fdc.s` mantenint exactament la mateixa ABI (`_assets_fdc_load_generic`, `GBANK_ADDR` actualitzat abans de cada `OUT (C), A`, `MUS_HOLD = 1` quan `dest_bank == 0xC1`, retorn `A=1, L=1` per compatibilitat `sdcccall(1)`/`sdcccall(0)`).

- Cada descriptor (`DiskFileDesc` o entrada del pool `LVLCHS`) ocupa 3 bytes: `[slot, off_lo, off_hi]`.
- Les dades en Flash NO duen capçalera AMSDOS de 128 bytes; el loader calcula `payload_len = _g_fdc_ondisk_bytes - 128` mantenint compatibilitat 1:1 amb `load_package()` i les taules `CRC16`.
- El bucle per blocs mapeja el `slot` actiu a Zone 1 (`0xC000..0xFFFF`), calcula `avail = 0x10000 - src`, copia amb `LDIR` cap a RAM destí (`< 0xC000`), i si arriba al final de la finestra de 16 KiB (`HL == 0x0000`) incrementa `slot` i continua a `0xC000`.
- En acabar desactiva Zone 1 (`bit 5 = 1`, valor `0x20` amb `IY = 0xBE0F`), restaura `home_bank` i neteja `MUS_HOLD`.

## 2. Paritat binària ("0 deriva") i seguretat de comandes

- **`ddn_disk_tables.h` / `ddn_front_tables.h`**: activats mitjançant `#ifdef DANDANATOR_BUILD` a `src/main.c` i `engine/front.c` sense tocar el codi DSK. Les matrius `g_*_chs[]` s'omplen amb la mateixa longitud exacta que `src/disk_tables.h` perquè `obj/dandanator/bluesb_ddn.map` mantingui exactament les mateixes adreces de símbols que `obj/bluesb.map` (reutilitzant tots els `.PAK` sense recompilar-los).
- **`MUSBANK_DDN.BIN`** (`8.448 B`): còpia de `obj/MUSBANK.BIN` que inclou el reproductor AKG, les cançons, el bloc `LVLCHS` (offset `0x1D00`, 862 B) substituït pels descriptors Dandanator (`scount = 2` -> `load_level_file()` copia 4 bytes del pool a `s_chs_buf`) i el motor SFX 50 Hz (`engine/sfx_classic.s` a `C1:0x7F5E..0x7FFF`, amb paritat d'àudio 1:1 respecte al DSK).
- **Guarda `0xFD 0xFD 0xFD`**: atès que `config_2 bit 5` queda a `0` per poder commutar slots en temps de joc, `tools/build_dandanator.py` escaneja tots els binaris generats per garantir que no hi ha cap seqüència accidental `\xFD\xFD\xFD` (només 5 al trampolí i 2 a `DDN_LOADER.BIN`, totes intencionades).

## 3. Mapa de slots (524.288 B, 12/32 slots usats, 320 KiB lliures)

- **Slot 0 (`0x0000..0x3FFF`)**: `ddn_boot.bin` (`0x0000`, 20 B) + `ddn_tramp.bin` (`0x0100`, 343 B).
- **Slots 1..10**: tots els actius empaquetats seqüencialment (`FSPLASH`, `FSELECT`, `FMAP`, `JAKE`, `ELWOOD`, `L1WORLD`..`L6ENEMI`, `MUSBANK_DDN` 8.448 B, `FDC`/`DDN_LOADER` 785 B, `FRONT_DDN` 2.480 B, `GAME_DDN` 15.426 B amb 0 deriva vs `bluesb.map`).
- **Slots 11..31** (més l'espai restant de l'slot 10): buits (`0xFF`, 320 KiB lliures).

## 4. Comandes de compilació i verificació

```powershell
# Compilar només la ROM Dandanator (sobre els artefactes ja existents d'obj/)
py -3 tools/build_dandanator.py

# Compilació completa des de zero: DSK + verificació + Dandanator ROM
py -3 tools/build.py --check --dandanator

# Verificació end-to-end headless a ZEsarUX 13.0 (Splash, Select, Map, L1..L6, load_front_bank, moviment)
py -3 tools/smoke_dandanator.py

# Verificar que bluesb.dsk segueix intacte
py -3 tools/smoke_test.py --dsk-only
```
