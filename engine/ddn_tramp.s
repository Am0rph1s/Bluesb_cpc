;; ============================================================================
;; ddn_tramp.s -- Dandanator Mini RAM trampoline (linked & executed at 0xB000)
;; Unmaps Zone 0 (0x0000..0x3FFF becomes CPC RAM), initializes CPC hardware,
;; copies GAME_DDN.BIN (C0:0x0100), DDN_LOADER.BIN (C6:0x7000), and
;; FRONT_DDN.BIN (C4:0x4000) from Flash via Zone 1 (0xC000..0xFFFF),
;; disables Zone 1, sets SP = 0x3FFE, and jumps to GAME_START.
;; ============================================================================
        .module ddn_tramp

        .globl GAME_START
        .globl MUS_HOLD_ADDR
        .globl DDN_GAME_SLOT
        .globl DDN_GAME_SRC
        .globl DDN_GAME_LEN
        .globl DDN_LOADER_SLOT
        .globl DDN_LOADER_SRC
        .globl DDN_LOADER_LEN
        .globl DDN_FRONT_SLOT
        .globl DDN_FRONT_SRC
        .globl DDN_FRONT_LEN

DDN_CMD  = 0xBE0F
TR_SLOT  = 0xBFE0
TR_SRC   = 0xBFE2
TR_DST   = 0xBFE4
TR_REM   = 0xBFE6

        .area _CODE

_ddn_tramp_start::
        ;; Map main 64K RAM (C0) before disabling Zone 0
        ld bc, #0x7FC0
        out (c), c

        ;; Explicitly disable Zone 0 & Zone 1 slots, then set config_2 = 0x8B:
        ;;   bit7=1 (config_2), bit6=0 (immediate), bit5=0 (cmds enabled),
        ;;   bit4=0, bit3=1 (Zone1=0xC000), bit2=0 (Zone0=0x0000),
        ;;   bit1=1 (Zone1 disabled), bit0=1 (Zone0 disabled)
        ld iy, #DDN_CMD
        ld b, #0x20
        .db 0xFD, 0xFD
        ld 0(iy), b
        ld c, #0x20
        .db 0xFD, 0xFD
        ld 0(iy), c
        ld a, #0x8B
        .db 0xFD, 0xFD
        ld 0(iy), a

        ;; Minimal CPC hardware init for cold power-on without firmware
        ld a, #0xC9             ;; RET at IM1 vector 0x0038
        ld (0x0038), a

        ;; PPI 8255: Group A/B mode 0, Port A/C out, Port B in (0x82)
        ld bc, #0xF782
        out (c), c
        ld bc, #0xF600
        out (c), c

        ;; Gate Array: RMR Mode 0 + ROMs off (0x8C), pens 0..15 + border = black (0x54)
        ld bc, #0x7F8C
        out (c), c
        ld c, #0x00
        xor a
tr_pen_lp:
        ld b, #0x7F
        out (c), a
        ld d, #0x54
        out (c), d
        inc a
        cp #17
        jr nz, tr_pen_lp

        ;; CRTC R0..R13 standard CPC 25-row mode (cold boot without firmware)
        ld hl, #tr_crtc_tbl
        ld c, #0x00
tr_crtc_lp:
        ld b, #0xBC
        out (c), c
        ld a, (hl)
        inc hl
        ld b, #0xBD
        out (c), a
        inc c
        ld a, c
        cp #0x0E
        jr nz, tr_crtc_lp

        ;; Mute AY-3-8912 (R7=0x3F mixer off, R8..R10=0x00 volumes off)
        ld de, #0x073F
        call tr_psg_write
        ld de, #0x0800
        call tr_psg_write
        ld de, #0x0900
        call tr_psg_write
        ld de, #0x0A00
        call tr_psg_write

        ;; Clear 0xBE00..0xBE0E FDC work area
        ld hl, #0xBE00
        ld de, #0xBE01
        ld bc, #14
        ld (hl), #0
        ldir

        ;; 1. Load GAME_DDN.BIN into C0:0x0100
        ld bc, #0x7FC0
        out (c), c
        ld hl, #DDN_GAME_SLOT
        ld a, l
        ld hl, #DDN_GAME_SRC
        ld de, #0x0100
        ld bc, #DDN_GAME_LEN
        call copy_flash

        ;; 2. Load DDN_LOADER.BIN into C6:0x7000
        ld bc, #0x7FC6
        out (c), c
        ld hl, #DDN_LOADER_SLOT
        ld a, l
        ld hl, #DDN_LOADER_SRC
        ld de, #0x7000
        ld bc, #DDN_LOADER_LEN
        call copy_flash

        ;; 3. Load FRONT_DDN.BIN into C4:0x4000
        ld bc, #0x7FC4
        out (c), c
        ld hl, #DDN_FRONT_SLOT
        ld a, l
        ld hl, #DDN_FRONT_SRC
        ld de, #0x4000
        ld bc, #DDN_FRONT_LEN
        call copy_flash

        ;; Restore main RAM (C0), clear MUS_HOLD_ADDR, launch GAME_START
        ld bc, #0x7FC0
        out (c), c
        xor a
        ld (MUS_HOLD_ADDR), a
        ld sp, #0x3FFE
        jp GAME_START

;; ----------------------------------------------------------------------------
;; copy_flash: A=slot, HL=0xC000+off, DE=dest_ram (<0xC000), BC=length
;; Uses IY=0xBE0F, Zone 1 at 0xC000..0xFFFF. Disables Zone 1 before returning.
;; ----------------------------------------------------------------------------
copy_flash:
        ld (TR_SLOT), a
        ld (TR_SRC), hl
        ld (TR_DST), de
        ld (TR_REM), bc

cf_lp:
        ld hl, (TR_REM)
        ld a, h
        or l
        jr z, cf_done

        ld a, (TR_SLOT)
        and #0x1F
        ld c, a
        .db 0xFD, 0xFD
        ld 0(iy), c

        ;; avail = 0x10000 - TR_SRC
        ld de, (TR_SRC)
        xor a
        ld l, a
        ld h, a
        sbc hl, de

        ;; chunk = min(TR_REM, avail) -> BC
        ld bc, (TR_REM)
        push hl
        or a
        sbc hl, bc
        pop hl
        jr nc, cf_use_rem
        ld b, h
        ld c, l
cf_use_rem:
        ld hl, (TR_REM)
        or a
        sbc hl, bc
        ld (TR_REM), hl

        ld hl, (TR_SRC)
        ld de, (TR_DST)
        ldir
        ld (TR_DST), de

        ld a, h
        or l
        jr nz, cf_done
        ld hl, #0xC000
        ld (TR_SRC), hl
        ld hl, #TR_SLOT
        inc (hl)
        jr cf_lp

cf_done:
        ld c, #0x20
        .db 0xFD, 0xFD
        ld 0(iy), c
        ret

;; D=PSG register, E=value (PPI Port A/C already set to output)
tr_psg_write:
        ld bc, #0xF400
        out (c), d
        ld bc, #0xF6C0
        out (c), c
        xor a
        out (c), a
        ld bc, #0xF400
        out (c), e
        ld bc, #0xF680
        out (c), c
        xor a
        out (c), a
        ret

tr_crtc_tbl:
        .db 0x3F, 0x28, 0x2E, 0x8E, 0x26, 0x00, 0x19, 0x1E
        .db 0x00, 0x07, 0x00, 0x00, 0x30, 0x00

        .area _DATA

