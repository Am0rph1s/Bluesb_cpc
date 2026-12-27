;; ============================================================================
;; plus_asic.s -- CPC Plus ASIC helpers in resident _CODE (0x0100..0x3FFF)
;; Except interruptible full uploads (see isr_plus.s), all ASIC page (0x7FB8) accesses run with DI, never read from 0x4000..0x7FFF
;; while ASIC is mapped, and unmap via 0x7FA0 before EI.
;; Sprite 128B nibble data is staged at resident _plus_stage first.
;; ============================================================================
        .module plus_asic
        .optsdcc -mz80 sdcccall(1)

        .globl _g_bank
        .globl _bank_set
        .globl _bank_restore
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
        .globl _plus_spr_flush
        .globl _plus_spr_init
        .globl _plus_spr_upload
        .globl _plus_spr_upload_exp
        .globl _g_plus_spr_expanded
        .globl _plus_set_scroll
        .globl _g_plus_sscr
        .globl _plus_set_split
        .globl _plus_set_pri
        .globl _plus_sfx_init
        .globl _plus_sfx_play
        .globl _plus_sfx_stop

.area _DATA

_plus_stage:        .ds 256
;; Ombra dels 16 sprites: 8 B per slot. [0]=dirty, [1..2]=x, [3..4]=y, [5]=mag
_plus_spr_shadow:   .ds 128
_g_plus_bg_pal12::  .ds 32
_g_plus_spr_pal12:: .ds 30
_g_plus_hud_pal12:: .ds 32

_g_plus_spr_slot::  .ds 1
_g_plus_spr_flip::  .ds 1
_g_plus_spr_clip::  .ds 1
_g_plus_spr_grate:: .ds 1
_g_plus_spr_expanded:: .db 0
_asic_copy_active:: .db 0
        .globl _g_plus_hud_split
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
;; void plus_spr_init(void)
;; Genera la taula byte>>4 a 0x3700 (256 B) i neteja la taula d'ombra.
;; ----------------------------------------------------------------------------
_plus_spr_init::
        xor a
        ld (_g_plus_spr_expanded), a
        ld hl, #_plus_spr_shadow
        ld de, #_plus_spr_shadow
        inc de
        ld bc, #127
        ld (hl), #0
        ldir

        ld hl, #0x3700
        xor a
        ld c, #16
init_lut_outer:
        ld b, #16
init_lut_inner:
        ld (hl), a
        inc hl
        djnz init_lut_inner
        inc a
        dec c
        jr nz, init_lut_outer
        ret

;; ----------------------------------------------------------------------------
;; void plus_spr_hide_all(void)
;; ----------------------------------------------------------------------------
_plus_spr_hide_all::
        ld hl, #_plus_spr_shadow
        ld de, #_plus_spr_shadow
        inc de
        ld bc, #127
        ld (hl), #0
        ldir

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
;; Marca el slot com a ocult a l'ombra (l'escriptura ASIC es difereix a flush).
;; ----------------------------------------------------------------------------
_plus_spr_hide::
        add a, a
        add a, a
        add a, a
        ld e, a
        ld d, #0
        ld hl, #_plus_spr_shadow
        add hl, de
        inc hl
        inc hl
        inc hl
        inc hl
        inc hl                  ;; HL = &shadow[slot].mag (offset 5)
        ld a, (hl)
        or a
        ret z                   ;; ja estava ocult: res a fer
        ld (hl), #0
        dec hl
        dec hl
        dec hl
        dec hl
        dec hl                  ;; HL = &shadow[slot].dirty (offset 0)
        ld (hl), #1
        ret

;; ----------------------------------------------------------------------------
;; void plus_spr_apply(u8 slot) -- A = slot
;; Desa x/y/mag a la taula d'ombra; l'escriptura ASIC es fa a plus_spr_flush.
;; ----------------------------------------------------------------------------
_plus_spr_apply::
        add a, a
        add a, a
        add a, a
        ld e, a
        ld d, #0
        ld hl, #_plus_spr_shadow
        add hl, de
        ld (hl), #1             ;; dirty
        inc hl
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
        ret

;; ----------------------------------------------------------------------------
;; void plus_spr_flush(void)
;; Escriu a ASIC tots els slots marcats dirty en una sola sessio ASIC.
;; ----------------------------------------------------------------------------
_plus_spr_flush::
        call asic_enter
        ld hl, #_plus_spr_shadow
        ld de, #0x6000
        ld b, #16
flush_lp:
        ld a, (hl)
        or a
        jr z, flush_skip
        ld (hl), #0
        inc hl
        ld a, (hl)
        ld (de), a
        inc hl
        inc de
        ld a, (hl)
        ld (de), a
        inc hl
        inc de
        ld a, (hl)
        ld (de), a
        inc hl
        inc de
        ld a, (hl)
        ld (de), a
        inc hl
        inc de
        ld a, (hl)
        ld (de), a
        inc hl
        inc hl
        inc hl                  ;; HL = seguent slot (base+8)
        inc de
        inc de
        inc de
        inc de                  ;; DE = seguent slot (base+8)
        jr flush_next
flush_skip:
        ld a, l
        add a, #8
        ld l, a
        jr nc, flush_skip_nc
        inc h
flush_skip_nc:
        ld a, e
        add a, #8
        ld e, a
flush_next:
        djnz flush_lp
        jp asic_exit

;; ----------------------------------------------------------------------------
;; void plus_spr_upload(const u8* src_128) -- HL = src_128 (in current bank)
;; Phase 1 (EI enabled): unpacks/flips/clips/grates 128B -> 256B into PLUS_STAGE
;; (0xBA00..0xBAFF) directly in central RAM (isr_plus preserves _g_bank).
;; Phase 2: copies 256B -> ASIC 0x4000 + slot*256 in sixteen 16B DI bursts
;; (~1.4 scanlines DI per burst) so PRI raster IRQs are never delayed.
;; ----------------------------------------------------------------------------
_plus_spr_upload::
        ;; Only ENEMIP from banks 13..18. Slots 30/31 hold expanded
        ;; normal/mirrored rows. Return to the caller's ROM before RET.
        ld a, (_g_bank)
        sub #13
        cp #6
        jr nc, up_packed
        ld b, a
        ld a, h
        sub #0xE0
        cp #5
        jr c, up_regular
        ;; Bank 13 only: EE00..EFFF maps to FC00..FFFF.
        ld a, b
        or a
        jr nz, up_packed
        ld a, h
        sub #0xEB
        cp #3
        jr nc, up_l1_tail
        ;; Bank 6: cells 11..13 at F000 (normal), F600 (mirrored).
        ld h, a
        add hl, hl
        ld a, (_g_plus_spr_flip)
        or a
        ld a, #0xF0
        jr z, up_l1_base
        ld a, #0xF6
up_l1_base:
        add a, h
        ld h, a
        ld a, #6
        jr up_exp_bank
up_l1_tail:
        sub #3
        cp #2
        jr nc, up_packed
        ld b, #6
up_regular:
        ld h, a
        add hl, hl              ;; includes vertical skip
        ld a, b
        add a, a
        ld c, a
        add a, a
        add a, a
        add a, c
        add a, h
        add a, #0xC0
        ld h, a
        ld a, (_g_plus_spr_flip)
        add a, #30
up_exp_bank:
        push hl
        call _bank_set
        pop hl
        push af
        call _plus_spr_upload_exp
        pop af
        jp _bank_restore
up_packed:
        ld b, h
        ld c, l                 ;; BC = src pointer
        ld de, #_plus_stage
        xor a
        ld (up_row), a

up_row_lp:
        ld a, (up_row)
        push bc
        ld c, a
        ld a, (_g_plus_spr_clip)
        cp c
        pop bc
        jp z, up_zero_row
        jp c, up_zero_row

        ld a, (_g_plus_spr_flip)
        or a
        jp nz, up_row_flip

        ;; Normal row: 8 bytes -> 16 ASIC bytes using LUT byte>>4 @ 0x3700
        ld hl, #0x3700
        .rept 8
        ld a, (bc)
        inc bc
        ld l, a
        ld a, (hl)
        ld (de), a
        inc de
        ld a, l
        and #0x0F
        ld (de), a
        inc de
        .endm
        jp up_row_next

up_row_flip:
        ;; H-flip row: read backwards from BC+7, swap nibbles (low first)
        ld a, c
        add a, #7
        ld c, a
        jr nc, up_f_no_c
        inc b
up_f_no_c:
        ld hl, #0x3700
        .rept 8
        ld a, (bc)
        dec bc
        ld l, a
        ld a, l
        and #0x0F
        ld (de), a
        inc de
        ld a, (hl)
        ld (de), a
        inc de
        .endm
        ;; BC = row_start-1 -> next row_start+8
        ld a, c
        add a, #9
        ld c, a
        jr nc, up_row_next
        inc b
        jr up_row_next

up_zero_row:
        ;; Zero out clipped rows without dereferencing out-of-frame
        ld a, c
        add a, #8
        ld c, a
        jr nc, up_z_no_c
        inc b
up_z_no_c:
        xor a
        .rept 16
        ld (de), a
        inc de
        .endm

up_row_next:
        ld a, (up_row)
        inc a
        ld (up_row), a
        cp #16
        jp nz, up_row_lp

        ;; Optional L1 grate mask applied on PLUS_STAGE (still EI!)
        ;; _g_plus_spr_grate: bit7=enable, bits4..2=wy_phase(0..7), bits1..0=wx_phase(0..3)
        ld a, (_g_plus_spr_grate)
        or a
        jr z, up_copy_asic

        ld b, a
        and #0x03
        ld c, a                 ;; C = wx_phase (0..3)
        ld a, b
        rrca
        rrca
        and #0x07
        ld (up_row), a          ;; up_row = wy_phase (0..7)
        ld a, (_g_grate_left)
        ld (up_gr_xlo), a
        ld a, (_g_grate_right)
        ld (up_gr_xhi), a
        ld de, #_plus_stage
        ld b, #0                ;; B = row 0..15
up_gr_row:
        ld a, (up_row)
        add a, b
        and #0x07
        ld hl, #grate_diamond_lut
        add a, l
        ld l, a
        jr nc, up_gr_no_carry
        inc h
up_gr_no_carry:
        ld a, (hl)
        push bc
        inc c
        dec c
        jr z, up_gr_rot_done
up_gr_rot_lp:
        rrca
        dec c
        jr nz, up_gr_rot_lp
up_gr_rot_done:
        ld l, a                 ;; L = rotated 4px-period diamond mask
        ld b, #16
        ld h, #0                ;; H = col 0..15
up_gr_col:
        rrc l
        jr nc, up_gr_skip       ;; bit == 0 -> not a fence wire
        ld a, (up_gr_xlo)
        cp h
        jr z, up_gr_chk_hi
        jr nc, up_gr_skip       ;; h < x_lo
up_gr_chk_hi:
        ld a, (up_gr_xhi)
        cp h
        jr c, up_gr_skip        ;; h >= x_hi
        jr z, up_gr_skip
        xor a
        ld (de), a
up_gr_skip:
        inc de
        inc h
        djnz up_gr_col
        pop bc
        inc b
        ld a, b
        cp #16
        jr nz, up_gr_row

up_copy_asic:
        ;; Phase 2: copy PLUS_STAGE (256B) -> ASIC sprite slot in 16 x 16B DI bursts
        ld hl, #_plus_stage
        ld a, (_g_plus_spr_slot)
        and #0x0F
        add a, #0x40
        ld d, a
        ld e, #0
        ld a, #16
        cp #16
        jr nz, upx_copy_lp
        ld a, (_g_plus_hud_split)
        or a
        jp nz, upx_full
        ld a, #16
        ;; LDI preserves A across each burst.
up_copy_lp:
        di
        ld bc, #0x7FB8
        out (c), c
        .rept 16
        ldi
        .endm
        ld bc, #0x7FA0
        out (c), c
        ei
        dec a
        jr nz, up_copy_lp
        ret

;; ----------------------------------------------------------------------------
;; void plus_spr_upload_exp(const u8* src_exp) -- HL = 16 B/row expanded source
;; Direct copy (no phase 1) from pre-expanded cart frames to ASIC slot.
;; ----------------------------------------------------------------------------
_plus_spr_upload_exp::
        ld a, (_g_plus_spr_slot)
        and #0x0F
        add a, #0x40
        ld d, a
        ld e, #0
        ld a, (_g_plus_spr_clip)
        or a
        jr z, upx_zeros
        cp #16
        jr nz, upx_copy_lp
        ld a, (_g_plus_hud_split)
        or a
        jp nz, upx_full
        ld a, #16
        ;; LDI preserves A across each burst.
upx_copy_lp:
        di
        ld bc, #0x7FB8
        out (c), c
        .rept 16
        ldi
        .endm
        ld bc, #0x7FA0
        out (c), c
        ei
        dec a
        jr nz, upx_copy_lp
upx_zeros:
        ld a, #16
        ld b, a
        ld a, (_g_plus_spr_clip)
        ld c, a
        ld a, b
        sub c
        jr z, upx_done
upx_zero_lp:
        push af
        di
        ld bc, #0x7FB8
        out (c), c
        xor a
        .rept 16
        ld (de), a
        inc de
        .endm
        ld bc, #0x7FA0
        out (c), c
        ei
        pop af
        dec a
        jr nz, upx_zero_lp
upx_done:
        ret

;; Split mode only. HL reads cartridge ROM, SP stays below 0x4000.
;; PRI remains serviceable throughout the copy. ISR restores the ASIC page.
upx_full:
        di
        ld (_asic_copy_active), a
        ld bc, #0x7FB8
        out (c), c
        ei
        ld a, #4
upx_full_loop:
        .rept 64
        ldi
        .endm
        dec a
        jp nz, upx_full_loop
        di
        ld bc, #0x7FA0
        out (c), c
        xor a
        ld (_asic_copy_active), a
        ei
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

;; ----------------------------------------------------------------------------
;; ASIC DMA Canal 0 SFX (PSG Canal C) -- Slot ROM 29 -> RAM base 0xC100..0xC7FF
;; ----------------------------------------------------------------------------
_plus_sfx_stop::
        xor a
        ld (0x7FF0), a
        call asic_enter
        xor a
        ld (0x6C0F), a
        jp asic_exit

_plus_sfx_init::
        call _plus_sfx_stop
        di
        ld a, (_g_bank)
        push af
        ld bc, #0xDF00
        ld a, #0x9D             ;; Upper ROM slot 29 (0x80 | 29)
        out (c), a
        ld hl, #0xC000          ;; llegeix de Upper ROM slot 29
        ld de, #0xC100          ;; escriu a RAM base sota Upper ROM
        ld bc, #0x0700          ;; 1792 B (0xC100..0xC7FF)
        ldir
        pop af
        or #0x80
        ld bc, #0xDF00
        out (c), a
        ei
        ret

;; void plus_sfx_play(u8 id) -- __sdcccall(1): A = id (0..10)
_plus_sfx_play::
        cp #11
        ret nc
        ld l, a
        ld h, #0
        add hl, hl
        add hl, hl              ;; HL = id * 4
        set 7, h
        set 6, h                ;; HL = 0xC000 + id * 4
        di
        ld a, (_g_bank)
        push af
        ld bc, #0xDF00
        ld a, #0x9D             ;; Upper ROM slot 29 (0x80 | 29)
        out (c), a
        ld e, (hl)
        inc hl
        ld d, (hl)
        inc hl
        ld b, (hl)
        inc hl
        ld c, (hl)              ;; DE = addr RAM base, B = prescaler, C = flags
        pop af
        or #0x80
        push bc
        ld bc, #0xDF00
        out (c), a
        pop bc
        ld a, c
        and #0x1F
        ld (0x7FF0), a          ;; durada en frames (50 Hz) per bloqueig Ch C
        ld a, c
        and #0x20
        ld (0x7FF1), a          ;; bits R7 canal C (0x20 = to pur, 0x00 = to + soroll)
        ld h, b                 ;; H = prescaler
        ld bc, #0x7FB8
        out (c), c
        xor a
        ld (0x6C0F), a
        ld a, e
        ld (0x6C00), a
        ld a, d
        ld (0x6C01), a
        ld a, h
        ld (0x6C02), a
        ld a, #0x01
        ld (0x6C0F), a
        jp asic_exit

;; Exact 8x4 diamond chain-link fence wire mask matching TILESETP0.BIN tile 196
;; (bit 0 = x%4==0, bit 1 = x%4==1, bit 2 = x%4==2, bit 3 = x%4==3, repeated in high nibble)
grate_diamond_lut:
        .db 0x22, 0x55, 0x55, 0x88, 0x88, 0x55, 0x55, 0x22
