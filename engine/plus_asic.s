;; ============================================================================
;; plus_asic.s -- CPC Plus ASIC helpers in resident _CODE (0x0100..0x3FFF)
;; All ASIC page (0x7FB8) accesses run with DI, never read from 0x4000..0x7FFF
;; while ASIC is mapped, and restore 0x7FA0 + (_g_bank) before EI.
;; Sprite 128B nibble data is staged at central RAM 0xBA00..0xBA7F first.
;; ============================================================================
        .module plus_asic
        .optsdcc -mz80 sdcccall(1)

        .globl _g_bank
        .globl _g_grate_left
        .globl _g_grate_right
        .globl _g_plus_bg_pal12
        .globl _g_plus_spr_pal12
        .globl _g_plus_hud_pal12
        .globl _g_plus_spr_slot
        .globl _g_plus_spr_flip
        .globl _g_plus_spr_clip
        .globl _g_plus_spr_grate
        .globl _g_plus_spr_x
        .globl _g_plus_spr_y
        .globl _g_plus_spr_mag
        .globl _g_plus_bubble_wx
        .globl _g_plus_bubble_wy
        .globl _g_plus_bubble_on

        .globl _plus_set_bg_pal
        .globl _plus_set_spr_pal
        .globl _plus_set_hud_pal
        .globl _plus_palette_black
        .globl _plus_palette_restore
        .globl _plus_set_pen12
        .globl _plus_spr_hide_all
        .globl _plus_spr_hide
        .globl _plus_spr_apply
        .globl _plus_spr_upload
        .globl _plus_set_scroll
        .globl _g_plus_sscr
        .globl _plus_set_split
        .globl _plus_set_pri

PLUS_STAGE = 0xBA00

        .area _DATA

_g_plus_bg_pal12::  .ds 32
_g_plus_spr_pal12:: .ds 30
_g_plus_hud_pal12:: .ds 32

_g_plus_spr_slot::  .ds 1
_g_plus_spr_flip::  .ds 1
_g_plus_spr_clip::  .ds 1
_g_plus_spr_grate:: .ds 1
_g_plus_spr_x::     .ds 2
_g_plus_spr_y::     .ds 2
_g_plus_spr_mag::   .ds 1
up_gr_xlo:          .db 0
up_gr_xhi:          .db 16
up_row:             .db 0
_g_plus_bubble_wx:: .dw 0
_g_plus_bubble_wy:: .dw 0
_g_plus_bubble_on:: .db 0
_g_plus_sscr::      .db 0

        .area _CODE

asic_enter:
        di
        ld bc, #0x7FB8
        out (c), c
        ret

asic_exit:
        ld bc, #0x7FA0
        out (c), c
        ld a, (_g_bank)
        ld b, #0x7F
        out (c), a
        ei
        ret

;; ----------------------------------------------------------------------------
;; void plus_set_bg_pal(const u8* pal32) -- HL = pal32 (may be in banked RAM)
;; Copies 32 bytes from current bank into _g_plus_bg_pal12, then writes ASIC
;; 0x6400..0x641F + black border 0x6420..0x6421.
;; ----------------------------------------------------------------------------
_plus_set_bg_pal::
        ld de, #_g_plus_bg_pal12
        ld bc, #32
        ldir
        call asic_enter
        ld hl, #_g_plus_bg_pal12
        ld de, #0x6400
        ld bc, #32
        ldir
        xor a
        ld (de), a
        inc de
        ld (de), a
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_set_spr_pal(const u8* pal30) -- HL = pal30
;; ----------------------------------------------------------------------------
_plus_set_spr_pal::
        ld de, #_g_plus_spr_pal12
        ld bc, #30
        ldir
        call asic_enter
        ld hl, #_g_plus_spr_pal12
        ld de, #0x6422
        ld bc, #30
        ldir
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_set_hud_pal(const u8* pal32) -- HL = pal32
;; ----------------------------------------------------------------------------
_plus_set_hud_pal::
        ld de, #_g_plus_hud_pal12
        ld bc, #32
        ldir
        ret

;; ----------------------------------------------------------------------------
;; void plus_palette_black(void)
;; ----------------------------------------------------------------------------
_plus_palette_black::
        call asic_enter
        ld hl, #0x6400
        ld de, #0x6401
        ld bc, #63
        ld (hl), #0
        ldir
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_palette_restore(void)
;; ----------------------------------------------------------------------------
_plus_palette_restore::
        call asic_enter
        ld hl, #_g_plus_bg_pal12
        ld de, #0x6400
        ld bc, #32
        ldir
        xor a
        ld (de), a
        inc de
        ld (de), a
        inc de
        ld hl, #_g_plus_spr_pal12
        ld bc, #30
        ldir
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_set_pen12(u8 pen, u16 rb_g) -- A = pen, DE = rb_g (E=RB, D=0G)
;; ----------------------------------------------------------------------------
_plus_set_pen12::
        add a, a
        ld c, a
        ld b, #0
        ld hl, #_g_plus_bg_pal12
        add hl, bc
        ld (hl), e
        inc hl
        ld (hl), d
        push de
        ld a, c
        call asic_enter
        ld hl, #0x6400
        ld c, a
        ld b, #0
        add hl, bc
        pop de
        ld (hl), e
        inc hl
        ld (hl), d
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_spr_hide_all(void)
;; ----------------------------------------------------------------------------
_plus_spr_hide_all::
        call asic_enter
        ld hl, #0x6004
        ld de, #8
        ld b, #16
        xor a
hide_all_lp:
        ld (hl), a
        add hl, de
        djnz hide_all_lp
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_spr_hide(u8 slot) -- A = slot
;; ----------------------------------------------------------------------------
_plus_spr_hide::
        add a, a
        add a, a
        add a, a
        add a, #4
        ld e, a
        ld d, #0x60
        call asic_enter
        xor a
        ld (de), a
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_spr_apply(u8 slot) -- A = slot
;; Writes _g_plus_spr_x, _g_plus_spr_y, _g_plus_spr_mag to 0x6000 + slot*8
;; ----------------------------------------------------------------------------
_plus_spr_apply::
        add a, a
        add a, a
        add a, a
        ld l, a
        ld h, #0x60
        call asic_enter
        ld a, (_g_plus_spr_x)
        ld (hl), a
        inc hl
        ld a, (_g_plus_spr_x + 1)
        ld (hl), a
        inc hl
        ld a, (_g_plus_spr_y)
        ld (hl), a
        inc hl
        ld a, (_g_plus_spr_y + 1)
        ld (hl), a
        inc hl
        ld a, (_g_plus_spr_mag)
        ld (hl), a
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_spr_upload(const u8* src_128) -- HL = src_128 (in current bank)
;; Phase 1 (EI enabled): unpacks/flips/clips/grates 128B -> 256B into PLUS_STAGE
;; (0xBA00..0xBAFF) directly in central RAM (isr_plus preserves _g_bank).
;; Phase 2: copies 256B -> ASIC 0x4000 + slot*256 in sixteen 16B DI bursts
;; (~1.4 scanlines DI per burst) so PRI raster IRQs are never delayed.
;; ----------------------------------------------------------------------------
_plus_spr_upload::
        ld de, #PLUS_STAGE
        xor a
        ld (up_row), a

up_row_lp:
        ld a, (up_row)
        ld c, a
        ld a, (_g_plus_spr_clip)
        cp c
        jr z, up_zero_row
        jr c, up_zero_row

        ld a, (_g_plus_spr_flip)
        or a
        jr nz, up_row_flip

        ;; Normal row: 8 source bytes -> 16 ASIC bytes left-to-right (no DI)
        ld b, #8
up_norm_lp:
        ld a, (hl)
        inc hl
        ld c, a
        rrca
        rrca
        rrca
        rrca
        and #0x0F
        ld (de), a
        inc de
        ld a, c
        and #0x0F
        ld (de), a
        inc de
        djnz up_norm_lp
        jr up_row_next

up_row_flip:
        ;; H-flip row: read HL+7 backwards, swap low/high nibbles (no DI)
        push hl
        ld a, l
        add a, #7
        ld l, a
        jr nc, up_f_no_c
        inc h
up_f_no_c:
        ld b, #8
up_flip_lp:
        ld a, (hl)
        dec hl
        ld c, a
        and #0x0F
        ld (de), a
        inc de
        ld a, c
        rrca
        rrca
        rrca
        rrca
        and #0x0F
        ld (de), a
        inc de
        djnz up_flip_lp
        pop hl
        ld a, l
        add a, #8
        ld l, a
        jr nc, up_row_next
        inc h
        jr up_row_next

up_zero_row:
        ;; Zero out clipped rows without dereferencing out-of-frame (HL)
        ld a, l
        add a, #8
        ld l, a
        jr nc, up_z_no_c
        inc h
up_z_no_c:
        xor a
        ld b, #16
up_z_lp:
        ld (de), a
        inc de
        djnz up_z_lp

up_row_next:
        ld a, (up_row)
        inc a
        ld (up_row), a
        cp #16
        jr nz, up_row_lp

        ;; Optional L1 grate mask applied on PLUS_STAGE (still EI!)
        ld a, (_g_plus_spr_grate)
        or a
        jr z, up_copy_asic

        and #0x01
        add a, a                ;; C = phase*2 (0 or 2)
        ld c, a
        ld de, #PLUS_STAGE
        ld a, (_g_grate_left)
        add a, a
        ld (up_gr_xlo), a
        ld a, (_g_grate_right)
        add a, a
        ld (up_gr_xhi), a
        ld b, #16               ;; 16 rows
up_gr_row:
        push bc
        ld b, #16               ;; col 0..15 -> track offset 0..15
        ld h, #0
up_gr_col:
        ld a, (up_gr_xlo)
        cp h
        jr z, up_gr_chk_hi
        jr nc, up_gr_skip       ;; h < x_lo
up_gr_chk_hi:
        ld a, (up_gr_xhi)
        cp h
        jr c, up_gr_skip        ;; h >= x_hi
        jr z, up_gr_skip
        ld a, h
        add a, c
        and #0x03
        cp #1
        jr nz, up_gr_skip       ;; 1px iron bar every 4 Mode-0 px
        xor a
        ld (de), a
up_gr_skip:
        inc de
        inc h
        dec b
        jr nz, up_gr_col
        pop bc
        djnz up_gr_row

up_copy_asic:
        ;; Phase 2: copy PLUS_STAGE (256B) -> ASIC sprite slot in 16 x 16B DI bursts
        ld hl, #PLUS_STAGE
        ld a, (_g_plus_spr_slot)
        and #0x0F
        add a, #0x40
        ld d, a
        ld e, #0
        ld a, #16
        ld (up_row), a
up_copy_lp:
        call asic_enter
        .rept 16
        ldi
        .endm
        call asic_exit
        ld a, (up_row)
        dec a
        ld (up_row), a
        jr nz, up_copy_lp
        ret

;; ----------------------------------------------------------------------------
;; void plus_set_scroll(u8 sscr) -- A = sscr -> 0x6804
;; ----------------------------------------------------------------------------
_plus_set_scroll::
        ld (_g_plus_sscr), a
        push af
        call asic_enter
        pop af
        ld (0x6804), a
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_set_split(u8 line, u16 ssa) -- A = line -> 0x6801, DE = ssa -> 0x6802/03
;; ASIC SSA format: 0x6802 = high byte (CRTC MA high | 0x20/0x30), 0x6803 = low byte
;; ----------------------------------------------------------------------------
_plus_set_split::
        push af
        push de
        call asic_enter
        pop de
        pop af
        ld (0x6801), a
        ld a, d
        ld (0x6802), a
        ld a, e
        ld (0x6803), a
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_set_pri(u8 line) -- A = line -> 0x6800
;; ----------------------------------------------------------------------------
_plus_set_pri::
        push af
        call asic_enter
        pop af
        ld (0x6800), a
        jp asic_exit
