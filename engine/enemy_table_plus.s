;; ============================================================================
;; enemy_table_plus.s - Taula de salts fixa en ROM (0xC000) per a 64K Plus
;; Frames ENEMIP (4096 B) a 0xE000..0xEFFF i s_spawn (234 B) a 0xF000..0xF0E9.
;; Dades mutables enllaçades en RAM a _DATA (0x7580).
;; ============================================================================
    .module enemy_table
    .optsdcc -mz80 sdcccall(1)

    .globl _en2_update
    .globl _en2_restore
    .globl _en2_draw
    .globl _en2_init
    .globl _en2_check_player_hit
    .globl _en2_check_crate_hit
    .globl _en2_room_exit

    .globl _s_enemies
    .globl _g_en_view_x
    .globl _s_en_active
    .globl _s_plus_en_key
    .globl _g_plus_spr_slot
    .globl _g_plus_spr_flip
    .globl _g_plus_spr_clip
    .globl _g_plus_spr_grate
    .globl _g_plus_spr_x
    .globl _g_plus_spr_y
    .globl _g_plus_spr_mag
    .globl _plus_spr_upload
    .globl _plus_spr_hide
    .globl _plus_spr_apply
    .globl _en2_plus_draw_pair
    .globl _en2_build_active
    .globl _bc_a

    .area _DATA
_s_en_visible::
    .ds     32

_s_hit_xmin::
    .ds     2
_s_hit_ymin::
    .ds     2
_s_hit_ymax::
    .ds     2
_s_hit_xw::
    .ds     1
_s_hit_use_he::
    .ds     1
s_ev_count:
    .db     0

_s_en_active::
    .ds     32
s_pe_cell:     .db 0
s_pe_flip:     .db 0
s_pe_sy8:      .db 0
s_pe_slot:     .db 0
s_pe_half:     .db 0
s_pe_cellcode: .db 0
s_pe_skip:     .db 0
s_pe_clip:     .db 0
s_pe_y:        .db 0
s_pe_syh:      .dw 0

    .area _CODE
_en_update::
    jp      _en2_update             ;; slot 0 -> 0xC000
_en_restore::
    jp      _en2_restore            ;; slot 1 -> 0xC003
_en_draw::
    jp      _en2_draw               ;; slot 2 -> 0xC006
_en_init::
    jp      _en2_init               ;; slot 3 -> 0xC009
_en_check_player_hit::
    jp      _en2_check_player_hit   ;; slot 4 -> 0xC00C
_en_check_crate_hit::
    jp      _en2_check_crate_hit    ;; slot 5 -> 0xC00F
_en_room_exit::
    jp      _en2_room_exit          ;; slot 6 -> 0xC012
_en_sprkey::
    ret                             ;; slot 7 -> 0xC015 (unused en Plus)

_en2_build_visible::
    push    ix
    push    iy
    ld      ix, #_s_enemies
    ld      iy, #_s_en_visible
    ld      de, (_g_en_view_x)  ;; DE = view_x constant
    ld      b, #26
    ld      c, #0
    xor     a
    ld      (s_ev_count), a
ev_loop$:
    ld      a, 10(ix)
    cp      #2
    jr      z, ev_next$
    ld      l, 0(ix)
    ld      h, 1(ix)
    or      a
    sbc     hl, de
    ;; Visible si (x - view_x) in [-15, 159]
    ld      a, h
    or      a
    jr      z, ev_pos$
    cp      #0xFF
    jr      nz, ev_next$
    ld      a, l
    cp      #0xF1               ;; -15
    jr      c, ev_next$
    jr      ev_vis$
ev_pos$:
    ld      a, l
    cp      #160
    jr      nc, ev_next$
ev_vis$:
    ld      a, c
    ld      (iy), a
    inc     iy
    ld      a, (s_ev_count)
    inc     a
    ld      (s_ev_count), a
ev_next$:
    .db     0xDD, 0x7D          ;; ld a, ixl
    add     a, #13
    .db     0xDD, 0x6F          ;; ld ixl, a
    jr      nc, ev_advance$
    .db     0xDD, 0x24          ;; inc ixh
ev_advance$:
    inc     c
    djnz    ev_loop$
    ld      a, (s_ev_count)
    pop     iy
    pop     ix
    ret

_en2_build_active::
    push    ix
    push    iy
    ld      ix, (_g_en_act_xmin)
    ld      iy, (_g_en_act_ymin8)
    ld      hl, #0xF000
    ld      de, #_s_en_active
    xor     a
    ex      af, af'
ea_loop$:
    ld      c, (hl)
    inc     hl
    ld      b, (hl)
    inc     hl
    ld      a, c
    .db     0xDD, 0x95          ;; sub a, ixl
    ld      c, a
    ld      a, b
    .db     0xDD, 0x9C          ;; sbc a, ixh
    cp      #1
    jr      c, ea_xok$
    jr      nz, ea_xskip$
    ld      a, c
    cp      #0x2D               ;; 300 = 0x012C
    jr      nc, ea_xskip$
ea_xok$:
    ld      c, (hl)
    inc     hl
    ld      b, (hl)
    inc     hl
    ld      a, c
    .db     0xFD, 0x95          ;; sub a, iyl
    ld      c, a
    ld      a, b
    .db     0xFD, 0x9C          ;; sbc a, iyh
    cp      #0x0E
    jr      c, ea_active$
    jr      nz, ea_next$
    ld      a, c
    cp      #0x11               ;; 3600 = 0x0E10
    jr      nc, ea_next$
ea_active$:
    ex      af, af'
    ld      (de), a
    inc     de
    ex      af, af'
    jr      ea_next$
ea_xskip$:
    inc     hl
    inc     hl
ea_next$:
    inc     hl
    inc     hl
    inc     hl
    inc     hl
    inc     hl
    ld      a, l
    cp      #0xEA               ;; 0xF000 + 26*9 = 0xF0EA
    jr      z, ea_done$
    ex      af, af'
    inc     a
    ex      af, af'
    jr      ea_loop$
ea_done$:
    ld      a, e
    sub     #<(_s_en_active)
    pop     iy
    pop     ix
    ret

;; ----------------------------------------------------------------------------
;; void en2_plus_draw_pair(u16 pack_sx, u16 sy8)
;; Fast paired update for enemy slots (top+bottom). Called from en2_draw after
;; its screen prefilter: pack = cell | flip<<4 | used<<5; hi arg byte = sx+16;
;; low arg byte of 2nd arg = sy+32.
;; ----------------------------------------------------------------------------
_en2_plus_draw_pair::
    ld      a,l                 ;; pack byte
    ld      (s_pe_cell),a
    ld      a,e                 ;; sy8
    ld      (s_pe_sy8),a
    ;; g_plus_spr_x = (sx8 - 16) * 4 = sx8*4 - 64
    ld      a,h
    ld      l,a
    ld      h,#0
    add     hl,hl
    add     hl,hl
    ld      de,#0xFFC0
    add     hl,de
    ld      (_g_plus_spr_x),hl
    ld      a,#0x0D
    ld      (_g_plus_spr_mag),a
    ;; unpack cell / flip / used
    ld      a,(s_pe_cell)
    ld      c,a
    and     #0x0F
    ld      (s_pe_cell),a
    ld      a,c
    and     #0x10
    jp      z, pe_flip0$
    ld      a,#1
    jp      pe_flip_set$
pe_flip0$:
    xor     a
pe_flip_set$:
    ld      (s_pe_flip),a
    ld      a,c
    and     #0xE0
    rrca
    rrca
    rrca
    rrca
    rrca
    add     a,a
    add     a,#4
    ld      (s_pe_slot),a
    xor     a
    ld      (s_pe_half),a
pe_half_loop$:
    ld      a,(s_pe_cell)
    add     a,a
    ld      b,a
    ld      a,(s_pe_half)
    or      b
    ld      (s_pe_cellcode),a
    ;; sy_h = sy8 - 32 + half*16 (signed 16-bit)
    ld      a,(s_pe_sy8)
    ld      l,a
    ld      h,#0
    ld      bc,#32
    or      a
    sbc     hl,bc
    ld      a,(s_pe_half)
    or      a
    jp      z, pe_syh_done$
    ld      de,#16
    add     hl,de
pe_syh_done$:
    ld      (s_pe_syh),hl
    ;; hide if sy_h >= 160 or sy_h <= -16
    ld      a,(s_pe_syh + 1)
    bit     7,a
    jp      nz, pe_neg$
    ld      a,(s_pe_syh)
    cp      #160
    jp      nc, pe_hide$
    jp      pe_visible$
pe_neg$:
    ld      a,(s_pe_syh)
    cp      #0xF1
    jp      c, pe_hide$
pe_visible$:
    ;; skip / y_draw / clip
    ld      a,(s_pe_syh + 1)
    bit     7,a
    jp      z, pe_pos$
    ld      a,(s_pe_syh)
    neg
    ld      (s_pe_skip),a
    ld      b,a
    ld      a,#16
    sub     b
    ld      (s_pe_clip),a
    xor     a
    ld      (s_pe_y),a
    jp      pe_geom_done$
pe_pos$:
    xor     a
    ld      (s_pe_skip),a
    ld      a,(s_pe_syh)
    ld      (s_pe_y),a
    ld      b,a
    add     a,#16
    cp      #161
    jp      c, pe_clip16$
    ld      a,#160
    sub     b
    ld      (s_pe_clip),a
    jp      pe_geom_done$
pe_clip16$:
    ld      a,#16
    ld      (s_pe_clip),a
pe_geom_done$:
    ;; key_hi = (cellcode << 1) | flip ; key_lo = (skip << 4) | (clip - 1)
    ld      a,(s_pe_cellcode)
    add     a,a
    ld      b,a
    ld      a,(s_pe_flip)
    or      b
    ld      b,a
    ld      a,(s_pe_skip)
    add     a,a
    add     a,a
    add     a,a
    add     a,a
    ld      c,a
    ld      a,(s_pe_clip)
    dec     a
    or      c
    ld      c,a
    ;; cache address = &s_plus_en_key[slot-4]
    ld      a,(s_pe_slot)
    sub     #4
    add     a,a
    ld      e,a
    ld      d,#0
    ld      hl,#_s_plus_en_key
    add     hl,de
    ld      a,(hl)
    cp      c
    jp      nz, pe_store_lo$
    inc     hl
    ld      a,(hl)
    cp      b
    jp      nz, pe_store_hi$
    jp      pe_after_upload$
pe_store_lo$:
    ld      (hl),c
    inc     hl
pe_store_hi$:
    ld      (hl),b
    ;; set upload globals
    ld      a,(s_pe_slot)
    ld      (_g_plus_spr_slot),a
    ld      a,(s_pe_flip)
    ld      (_g_plus_spr_flip),a
    ld      a,(s_pe_clip)
    ld      (_g_plus_spr_clip),a
    xor     a
    ld      (_g_plus_spr_grate),a
    ;; src = 0xE000 + cellcode*128 + skip*8
    ld      a,(s_pe_cellcode)
    ld      l,a
    ld      h,#0
    add     hl,hl
    add     hl,hl
    add     hl,hl
    add     hl,hl
    add     hl,hl
    add     hl,hl
    add     hl,hl
    ld      de,#0xE000
    add     hl,de
    ld      a,(s_pe_skip)
    add     a,a
    add     a,a
    add     a,a
    ld      e,a
    ld      d,#0
    add     hl,de
    call    _plus_spr_upload
pe_after_upload$:
    ld      a,(s_pe_y)
    ld      (_g_plus_spr_y),a
    xor     a
    ld      (_g_plus_spr_y + 1),a
    ld      a,(s_pe_slot)
    call    _plus_spr_apply
    jp      pe_next_half$
pe_hide$:
    ld      a,(s_pe_slot)
    call    _plus_spr_hide
pe_next_half$:
    ld      a,(s_pe_half)
    or      a
    jp      nz, pe_done$
    ld      a,#1
    ld      (s_pe_half),a
    ld      a,(s_pe_slot)
    inc     a
    ld      (s_pe_slot),a
    jp      pe_half_loop$
pe_done$:
    ret

    .globl _en2_hit_box_fast
_en2_hit_box_fast::
    push    ix
    push    iy
    ld      ix, #_s_enemies
    ld      iy, #0xF000           ;; s_spawn @ ROM 0xF000 (slot ENEMI)
    ld      c, #0
    ld      a, (_s_hit_xw)
    ld      b, a                  ;; B = xw constant

hb_loop$:
    ld      a, 10(ix)
    or      a
    jp      nz, hb_next$

    ld      l, 0(ix)
    ld      h, 1(ix)
    ld      de, (_s_hit_xmin)
    or      a
    sbc     hl, de
    ld      a, h
    or      a
    jr      nz, hb_next$
    ld      a, l
    cp      b
    jr      nc, hb_next$

    ld      a, 4(iy)
    cp      #8
    jr      z, hb_next$

    ld      e, #16
    ld      a, (_s_hit_use_he)
    or      a
    jr      z, hb_have_top$
    ld      a, 4(iy)
    cp      #24
    jr      z, hb_top22$
    cp      #29
    jr      z, hb_top22$
    cp      #30
    jr      z, hb_top22$
    cp      #25
    jr      z, hb_top14$
    cp      #28
    jr      z, hb_top14$
    cp      #19
    jr      z, hb_have_top$
    cp      #4
    jr      z, hb_top4$
    ld      e, #2
    jr      hb_have_top$
hb_top22$:
    ld      e, #22
    jr      hb_have_top$
hb_top14$:
    ld      e, #14
    jr      hb_have_top$
hb_top4$:
    ld      e, #4
hb_have_top$:
    ld      l, 2(ix)
    ld      h, 3(ix)
    sra     h
    rr      l
    sra     h
    rr      l
    sra     h
    rr      l
    push    hl
    ld      d, #0
    add     hl, de
    ld      de, (_s_hit_ymax)
    call    hb_signed_lt
    jr      nc, hb_y_fail$
    pop     hl
    ld      de, #32
    add     hl, de
    ld      de, (_s_hit_ymin)
    call    hb_signed_lt
    jr      c, hb_next$
    ld      a, c
    jr      hb_return$

hb_y_fail$:
    pop     hl
hb_next$:
    ld      de, #13
    add     ix, de
    ld      de, #9
    add     iy, de
    inc     c
    ld      a, c
    cp      #26
    jp      c, hb_loop$
    ld      a, #0xFF
hb_return$:
    pop     iy
    pop     ix
    ret

hb_signed_lt:
    ld      a, h
    xor     d
    and     #0x80
    jr      nz, hb_sign_diff$
    sbc     hl, de
    ret
hb_sign_diff$:
    ld      a, h
    rla
    ret
