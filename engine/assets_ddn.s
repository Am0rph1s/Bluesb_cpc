;; ============================================================================
;; assets_ddn.s -- Dandanator Mini 512 KiB Flash loader backend
;; Drop-in replacement for engine/assets_fdc.s with the same ABI:
;;   extern u8 assets_fdc_load_generic(void);
;; Uses Dandanator Zone 1 at 0xC000..0xFFFF (config_2 = 0x8B set by boot).
;; Descriptor pointed to by _g_fdc_chs_table (3 bytes):
;;   byte 0: flash slot (0..31)
;;   byte 1..2: offset within slot (0x0000..0x3FFF, little-endian)
;; Payload in Flash has NO 128-byte AMSDOS header, while _g_fdc_ondisk_bytes
;; still carries (payload_len + 128) for full parity with disk_tables/LVLCHS.
;; Uses g_fdc_work (0xBE00..0xBE07) as scratch so _DATA stays <= 785 bytes.
;; ============================================================================
        .module assets_ddn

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
DDN_CMD  = 0xBE0F

        .area _CODE

_assets_fdc_load_generic::
        push ix
        push iy
        di

        ;; payload_len = _g_fdc_ondisk_bytes - 128
        ;; Carry is set iff _g_fdc_ondisk_bytes >= 128.
        ld hl, (_g_fdc_ondisk_bytes)
        ld de, #-128
        add hl, de
        jp nc, ddn_done_ok
        ld a, h
        or l
        jp z, ddn_done_ok
        ld (SCR_REM), hl

        ;; Protect music player in C1 if loading into bank 0xC1
        ld a, (_g_fdc_dest_bank)
        cp #0xC1
        jr nz, ddn_no_hold
        ld a, #1
        ld (MUS_HOLD), a
ddn_no_hold:

        ;; Switch to home_bank to read the 3-byte Flash descriptor (slot, off_lo, off_hi)
        ld a, (_g_fdc_home_bank)
        call ddn_set_bank
        ld hl, (_g_fdc_chs_table)
        ld a, (hl)
        ld (SCR_SLOT), a
        inc hl
        ld e, (hl)
        inc hl
        ld d, (hl)
        ld a, d
        or #0xC0                ;; Zone 1 window base = 0xC000
        ld d, a
        ld (SCR_SRC), de

        ld hl, (_g_fdc_dest_addr)
        ld (SCR_DST), hl

        ;; Switch to destination RAM bank (kept active across chunks)
        ld a, (_g_fdc_dest_bank)
        call ddn_set_bank

        ld iy, #DDN_CMD

ddn_chunk_lp:
        ld hl, (SCR_REM)
        ld a, h
        or l
        jr z, ddn_finish

        ;; Map current Flash slot (bits 4..0, bit 5=0 enable) into Zone 1
        ld a, (SCR_SLOT)
        and #0x1F
        ld c, a
        .db 0xFD, 0xFD
        ld 0(iy), c

        ;; avail = 0x10000 - SCR_SRC (in 1..0x4000)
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
        jr nc, ddn_use_rem
        ld b, h
        ld c, l
ddn_use_rem:
        ;; SCR_REM -= BC
        ld hl, (SCR_REM)
        or a
        sbc hl, bc
        ld (SCR_REM), hl

        ;; Copy chunk from Zone 1 Flash (0xC000..0xFFFF) to RAM (< 0xC000)
        ld hl, (SCR_SRC)
        ld de, (SCR_DST)
        ldir
        ld (SCR_DST), de

        ;; If HL wrapped to 0x0000, advance to slot+1 at 0xC000
        ld a, h
        or l
        jr nz, ddn_finish
        ld hl, #0xC000
        ld (SCR_SRC), hl
        ld hl, #SCR_SLOT
        inc (hl)
        jr ddn_chunk_lp

ddn_finish:
        ;; Disable Zone 1 Flash (bit 5 = 1)
        ld c, #0x20
        .db 0xFD, 0xFD
        ld 0(iy), c

        ;; Restore caller's home bank
        ld a, (_g_fdc_home_bank)
        call ddn_set_bank

        ;; Symmetric cleanup of MUS_HOLD
        ld a, (_g_fdc_dest_bank)
        cp #0xC1
        jr nz, ddn_done_ok
        xor a
        ld (MUS_HOLD), a

ddn_done_ok:
        ei
        pop iy
        pop ix
        ld a, #1
        ld l, a
        ret

ddn_set_bank:
        ld (GBANK_ADDR), a
        ld bc, #0x7F00
        out (c), a
        ret
