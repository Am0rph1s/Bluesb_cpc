;; ============================================================================
;; plus_tramp.s -- CPC 6128 Plus RAM trampoline (linked & executed at 0xB000)
;; 1) Maps main 64K RAM (0x7FC0) and disables internal ROMs (0x7F8C)
;; 2) Initializes PPI, AY mute, CRTC R0..R13, and unlocks CPC Plus ASIC
;; 3) Zeroes ASIC palettes (0x6400..0x643F), sprite regs (0x6000..0x607F),
;;    and display control (0x6800..0x6805)
;; 4) Streams GAME_PLUS.BIN (C0:0x0100), PLUS_LOADER.BIN (C6:0x7000), and
;;    FRONT_PLUS.BIN (C4:0x4000) from .CPR cartridge banks via Upper ROM
;; 5) Clears MUS_HOLD_ADDR, sets SP = 0x3FFE, and jumps to GAME_START
;; ============================================================================
        .module plus_tramp

        .globl GAME_START
        .globl MUS_HOLD_ADDR
        .globl PLUS_GAME_SLOT
        .globl PLUS_GAME_SRC
        .globl PLUS_GAME_LEN
        .globl PLUS_LOADER_SLOT
        .globl PLUS_LOADER_SRC
        .globl PLUS_LOADER_LEN
        .globl PLUS_FRONT_SLOT
        .globl PLUS_FRONT_SRC
        .globl PLUS_FRONT_LEN

TR_SLOT = 0xBFE0
TR_SRC  = 0xBFE2
TR_DST  = 0xBFE4
TR_REM  = 0xBFE6

        .area _CODE

_plus_tramp_start::
        ;; Main 64K RAM active, both internal ROMs disabled (Mode 0)
        ld bc, #0x7FC0
        out (c), c
        ld bc, #0x7F8C
        out (c), c

        ;; Safe IM1 vector before any future EI
        ld a, #0xC9
        ld (0x0038), a

        ;; PPI 8255: Group A/B mode 0, Port A/C out, Port B in
        ld bc, #0xF782
        out (c), c
        ld bc, #0xF600
        out (c), c

        ;; CRTC R0..R13 standard 25-row mode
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

        ;; Unlock CPC Plus ASIC: send dummy non-0xFF byte, then 17-byte sequence to 0xBC00
        ld b, #0xBC
        xor a
        out (c), a
        ld hl, #tr_asic_seq
        ld d, #17
tr_unlock_lp:
        ld a, (hl)
        inc hl
        out (c), a
        dec d
        jr nz, tr_unlock_lp

        ;; Mute AY-3-8912 (R7=0x3F mixer off, R8..R10=0x00 volume off)
        ld de, #0x073F
        call tr_psg_write
        ld de, #0x0800
        call tr_psg_write
        ld de, #0x0900
        call tr_psg_write
        ld de, #0x0A00
        call tr_psg_write

        ;; Map ASIC registers at 0x4000..0x7FFF and clear palettes/sprites/PRI/SPLT/SSCR
        ld bc, #0x7FB8
        out (c), c

        ;; Clear 0x6000..0x607F (128 B sprites)
        ld hl, #0x6000
        ld de, #0x6001
        ld bc, #127
        ld (hl), #0
        ldir

        ;; Clear 0x6400..0x643F (64 B palettes)
        ld hl, #0x6400
        ld de, #0x6401
        ld bc, #63
        ld (hl), #0
        ldir

        ;; Clear 0x6800..0x6805 (PRI, SPLT, SSAH, SSAL, SSCR, IVR)
        ld hl, #0x6800
        ld de, #0x6801
        ld bc, #5
        ld (hl), #0
        ldir

        ;; Unmap ASIC
        ld bc, #0x7FA0
        out (c), c

        ;; Clear 0xBE00..0xBE0F FDC work scratch
        ld hl, #0xBE00
        ld de, #0xBE01
        ld bc, #15
        ld (hl), #0
        ldir

        ;; 1. Copy GAME_PLUS.BIN -> C0:0x0100
        ld bc, #0x7FC0
        out (c), c
        ld hl, #PLUS_GAME_SLOT
        ld a, l
        ld hl, #PLUS_GAME_SRC
        ld de, #0x0100
        ld bc, #PLUS_GAME_LEN
        call copy_cpr

        ;; 2. Copy PLUS_LOADER.BIN -> C6:0x7000
        ld bc, #0x7FC6
        out (c), c
        ld hl, #PLUS_LOADER_SLOT
        ld a, l
        ld hl, #PLUS_LOADER_SRC
        ld de, #0x7000
        ld bc, #PLUS_LOADER_LEN
        call copy_cpr

        ;; 3. Copy FRONT_PLUS.BIN -> C4:0x4000
        ld bc, #0x7FC4
        out (c), c
        ld hl, #PLUS_FRONT_SLOT
        ld a, l
        ld hl, #PLUS_FRONT_SRC
        ld de, #0x4000
        ld bc, #PLUS_FRONT_LEN
        call copy_cpr

        ;; Restore main RAM (C0), clear MUS_HOLD_ADDR, jump to GAME_START
        ld bc, #0x7FC0
        out (c), c
        xor a
        ld (MUS_HOLD_ADDR), a
        ld sp, #0x3FFE
        jp GAME_START

;; ----------------------------------------------------------------------------
;; copy_cpr: A=bank (0..31), HL=0xC000+off, DE=dest_ram (<0xC000), BC=length
;; Maps cartridge bank via 0xDF00 (0x80|bank) + 0x7F84 (Upper ROM ON),
;; disables Upper ROM (0x7F8C) before returning.
;; ----------------------------------------------------------------------------
copy_cpr:
        ld (TR_SLOT), a
        ld (TR_SRC), hl
        ld (TR_DST), de
        ld (TR_REM), bc

cc_lp:
        ld hl, (TR_REM)
        ld a, h
        or l
        jr z, cc_done

        ;; Select CPR bank in Upper ROM (0x80 | bank)
        ld a, (TR_SLOT)
        and #0x1F
        or #0x80
        ld bc, #0xDF00
        out (c), a
        ld bc, #0x7F84
        out (c), c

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
        jr nc, cc_use_rem
        ld b, h
        ld c, l
cc_use_rem:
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
        jr nz, cc_done
        ld hl, #0xC000
        ld (TR_SRC), hl
        ld hl, #TR_SLOT
        inc (hl)
        jr cc_lp

cc_done:
        ld bc, #0x7F8C
        out (c), c
        ret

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

tr_asic_seq:
        .db 0xFF, 0x00, 0xFF, 0x77, 0xB3, 0x51, 0xA8, 0xD4
        .db 0x62, 0x39, 0x9C, 0x46, 0x2B, 0x15, 0x8A, 0xCD
        .db 0xEE

        .area _DATA
