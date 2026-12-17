;; ============================================================================
;; assets_plus.s -- CPC Plus .CPR 512 KiB cartridge loader backend
;; Drop-in replacement for engine/assets_fdc.s with the same ABI:
;;   extern u8 assets_fdc_load_generic(void);
;; Descriptor pointed to by _g_fdc_chs_table (3 bytes):
;;   byte 0: CPR bank (0..31)
;;   byte 1..2: offset within bank (0x0000..0x3FFF, little-endian)
;; Uses g_fdc_work (0xBE00..0xBE07) as scratch so _DATA stays <= 785 bytes.
;; ============================================================================
        .module assets_plus

        .globl _assets_fdc_load_generic
        .globl _g_fdc_ondisk_bytes
        .globl _g_fdc_sector_count
        .globl _g_fdc_chs_table
        .globl _g_fdc_dest_bank
        .globl _g_fdc_dest_addr
        .globl _g_fdc_home_bank
        .globl MUS_HOLD
        .globl GBANK_ADDR

SCR_REM  = 0xBE00
SCR_DST  = 0xBE02
SCR_SRC  = 0xBE04
SCR_SLOT = 0xBE06

        .area _CODE

_assets_fdc_load_generic::
        push ix
        di

        ;; payload_len = _g_fdc_ondisk_bytes - 128
        ld hl, (_g_fdc_ondisk_bytes)
        ld de, #-128
        add hl, de
        jp nc, plus_done_ok
        ld a, h
        or l
        jp z, plus_done_ok
        ld (SCR_REM), hl

        ;; Protect music player in C1 if loading into bank 0xC1
        ld a, (_g_fdc_dest_bank)
        cp #0xC1
        jr nz, plus_no_hold
        ld a, #1
        ld (MUS_HOLD), a
plus_no_hold:

        ;; Switch to home_bank to read the 3-byte CPR descriptor (bank, off_lo, off_hi)
        ld a, (_g_fdc_home_bank)
        call plus_set_bank
        ld hl, (_g_fdc_chs_table)
        ld a, (hl)
        ld (SCR_SLOT), a
        inc hl
        ld e, (hl)
        inc hl
        ld d, (hl)
        ld a, d
        or #0xC0                ;; Upper ROM window base = 0xC000
        ld d, a
        ld (SCR_SRC), de

        ld hl, (_g_fdc_dest_addr)
        ld (SCR_DST), hl

        ;; Switch to destination RAM bank (kept active across chunks)
        ld a, (_g_fdc_dest_bank)
        call plus_set_bank

plus_chunk_lp:
        ld hl, (SCR_REM)
        ld a, h
        or l
        jr z, plus_finish

        ;; Map CPR bank (0x80 | slot) into Upper ROM (0xC000..0xFFFF)
        ld a, (SCR_SLOT)
        and #0x1F
        or #0x80
        ld bc, #0xDF00
        out (c), a
        ld bc, #0x7F84
        out (c), c

        ;; avail = 0x10000 - SCR_SRC
        ld de, (SCR_SRC)
        xor a
        ld l, a
        ld h, a
        sbc hl, de

        ;; chunk = min(SCR_REM, avail) -> BC
        ld bc, (SCR_REM)
        push hl
        or a
        sbc hl, bc
        pop hl
        jr nc, plus_use_rem
        ld b, h
        ld c, l
plus_use_rem:
        ld hl, (SCR_REM)
        or a
        sbc hl, bc
        ld (SCR_REM), hl

        ;; Copy chunk from Upper ROM CPR bank (0xC000..0xFFFF) to RAM (< 0xC000)
        ld hl, (SCR_SRC)
        ld de, (SCR_DST)
        ldir
        ld (SCR_DST), de

        ;; If HL wrapped to 0x0000, advance to bank+1 at 0xC000
        ld a, h
        or l
        jr nz, plus_finish
        ld hl, #0xC000
        ld (SCR_SRC), hl
        ld hl, #SCR_SLOT
        inc (hl)
        jr plus_chunk_lp

plus_finish:
        ;; Disable Upper ROM (both ROMs off, Mode 0)
        ld bc, #0x7F8C
        out (c), c

        ;; Restore caller's home bank
        ld a, (_g_fdc_home_bank)
        call plus_set_bank

        ;; Symmetric cleanup of MUS_HOLD
        ld a, (_g_fdc_dest_bank)
        cp #0xC1
        jr nz, plus_done_ok
        xor a
        ld (MUS_HOLD), a

plus_done_ok:
        ei
        pop ix
        ld a, #1
        ld l, a
        ret

plus_set_bank:
        ld (GBANK_ADDR), a
        ld bc, #0x7F00
        out (c), a
        ret
