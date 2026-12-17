;; ============================================================================
;; enemy_table_plus.s - Taula de salts fixa al Banc C6 per a CPC 6128 Plus
;; Enllaçada a 0x5A00; frames ENEMIP (4096 B) a 0x4000..0x4FFF i
;; s_spawn (234 B) a 0x5000..0x50E9. Sense cache ZX0 ni flip SW ni _hud_copy.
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
    .globl _bc_a

    .area _CODE

_en_update::
    jp      _en2_update             ;; slot 0 -> 0x5A00
_en_restore::
    jp      _en2_restore            ;; slot 1 -> 0x5A03
_en_draw::
    jp      _en2_draw               ;; slot 2 -> 0x5A06
_en_init::
    jp      _en2_init               ;; slot 3 -> 0x5A09
_en_check_player_hit::
    jp      _en2_check_player_hit   ;; slot 4 -> 0x5A0C
_en_check_crate_hit::
    jp      _en2_check_crate_hit    ;; slot 5 -> 0x5A0F
_en_room_exit::
    jp      _en2_room_exit          ;; slot 6 -> 0x5A12
_en_sprkey::
    ret                             ;; slot 7 -> 0x5A15 (unused en Plus)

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

_en2_build_visible::
    push    ix
    push    iy
    ld      ix, #_s_enemies
    ld      iy, #_s_en_visible
    ld      b, #26
    ld      c, #0
    ld      d, #0
ev_loop$:
    ld      a, 10(ix)
    cp      #2
    jr      z, ev_next$
    ld      l, 0(ix)
    ld      h, 1(ix)
    push    de
    ld      a, (_g_en_view_x)
    ld      e, a
    ld      a, (_g_en_view_x + 1)
    ld      d, a
    or      a
    sbc     hl, de
    ld      de, #15
    add     hl, de
    ld      de, #175
    or      a
    sbc     hl, de
    pop     de
    jr      nc, ev_next$
    ld      a, c
    ld      (iy), a
    inc     iy
    inc     d
ev_next$:
    .db     0xDD, 0x7D          ;; ld a, ixl
    add     a, #13
    .db     0xDD, 0x6F          ;; ld ixl, a
    jr      nc, ev_advance$
    .db     0xDD, 0x24          ;; inc ixh
ev_advance$:
    inc     c
    djnz    ev_loop$
    ld      a, d
    pop     iy
    pop     ix
    ret

    .globl _en2_hit_box_fast
_en2_hit_box_fast::
    push    ix
    push    iy
    ld      ix, #_s_enemies
    ld      iy, #0x5000           ;; s_spawn @ C6:0x5000 (després de 4096 B ENEMIP)
    ld      c, #0

hb_loop$:
    ld      a, 10(ix)
    or      a
    jp      nz, hb_next$

    ld      l, 0(ix)
    ld      h, 1(ix)
    ld      a, (_s_hit_xmin)
    ld      e, a
    ld      a, l
    sub     e
    ld      l, a
    ld      a, (_s_hit_xmin + 1)
    ld      e, a
    ld      a, h
    sbc     e
    ld      h, a
    jr      nz, hb_next$
    ld      a, (_s_hit_xw)
    ld      b, a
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
    .db     0xDD, 0x7D
    add     a, #13
    .db     0xDD, 0x6F
    jr      nc, hb_spawn_advance$
    .db     0xDD, 0x24
hb_spawn_advance$:
    .db     0xFD, 0x7D
    add     a, #9
    .db     0xFD, 0x6F
    jr      nc, hb_index_advance$
    .db     0xFD, 0x24
hb_index_advance$:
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
