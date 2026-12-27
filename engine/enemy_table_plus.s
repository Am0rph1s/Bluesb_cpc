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
    .globl _g_cam_y_px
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

    .globl _g_cam_x_px
_en2_plus_draw_visible::
    push    ix
    push    iy
    ld      ix, #_s_enemies
    ;; Keep the original coarse X bounds. Check fine scroll before allocating a slot.
    ld      de, (_g_en_view_x)
    ld      hl, #15
    or      a
    sbc     hl, de
    ex      de, hl
    ;; The C clip accepts -31..159 after arithmetic shift by 3.
    ;; Keep the lower bound in SUB8 on the stack for X candidates.
    ld      hl, (_g_cam_y_px)
    add     hl, hl
    add     hl, hl
    add     hl, hl
    ld      bc, #-248
    add     hl, bc
    push    hl
    ld      bc, #0x1A00         ;; 26 entries, starting at index 0
    xor     a
    ld      (s_ev_count), a
ev_loop$:
    ld      a, 10(ix)
    cp      #2
    jr      z, ev_next$
    ld      l, 0(ix)
    ld      h, 1(ix)
    add     hl, de
    ld      a, h
    or      a
    jr      nz, ev_next$
    ld      a, l
    cp      #175
    jr      nc, ev_next$
    pop     hl
    push    hl
    ld      a, 2(ix)
    sub     l
    ld      l, a
    ld      a, 3(ix)
    sbc     a, h
    ld      h, a
    cp      #5
    jr      c, ev_vis$
    jr      nz, ev_next$
    ld      a, l
    cp      #0xF8               ;; 191 * 8 = 0x05F8, exclusive
    jr      nc, ev_next$
ev_vis$:
    ;; HL = y8 - cam_y*8 + 248. Convert to sy+32 only for survivors.
    push    bc
    push    de
    .rept 3
    srl     h
    rr      l
    .endm
    inc     l
    ld      e, l
    ld      hl, (_g_cam_x_px)
    ld      a, 0(ix)
    sub     l
    add     a, #16              ;; coarse clip guarantees sx >= -15
    cp      #176
    jr      nc, ev_skip$
    ld      d, a
    ;; Spawn is 9 bytes, all 26 records fit in page F0.
    ld      a, c
    add     a, a
    add     a, a
    add     a, a
    add     a, c
    ld      l, a
    ld      h, #0xF0
    push    hl
    pop     iy
    call    ev_pose
    ld      h, d
    call    _en2_plus_draw_pair
    ld      a, (s_ev_count)
    inc     a
    ld      (s_ev_count), a
    cp      #5
    pop     de
    pop     bc
    jr      z, ev_done$
    jr      ev_next$
ev_skip$:
    pop     de
    pop     bc
ev_next$:
    .db     0xDD, 0x7D          ;; ld a, ixl
    add     a, #13
    .db     0xDD, 0x6F          ;; ld ixl, a
    jr      nc, ev_advance$
    .db     0xDD, 0x24          ;; inc ixh
ev_advance$:
    inc     c
    djnz    ev_loop$
ev_done$:
    pop     hl
    ld      a, (s_ev_count)
    pop     iy
    pop     ix
    ret

    ;; IX = Enemy, IY = Spawn. Preserve DE (sy+32, sx+16).
    ;; L = cell | flip<<4 | used<<5. Match enemy.c animation rules.
ev_pose:
    ld      l, 6(iy)
    ld      a, 4(iy)
    cp      #31
    jr      nz, pose_other$
    ld      a, 9(ix)
    or      a
    jr      nz, pose_aim$
    jr      pose_walk$
pose_other$:
    ld      b, a
    ld      a, 9(ix)
    cp      #5                  ;; shoot_timer > SHOOT_CYCLE_FRAMES - AIM_FRAMES
    jr      c, pose_idle$
    ld      a, b
    cp      #4
    jr      z, pose_aim$
    cp      #26
    jr      z, pose_aim$
    cp      #17
    jr      z, pose_throw$
    cp      #21
    jr      z, pose_throw$
    cp      #23
    jr      nz, pose_pack$
pose_throw$:
    ld      l, 8(iy)
    jr      pose_pack$
pose_aim$:
    ld      l, 7(iy)
    jr      pose_pack$
pose_idle$:
    or      a
    jr      nz, pose_pack$
    ld      a, 7(iy)
    cp      l
    jr      z, pose_pack$
    ld      a, 5(iy)
    or      a
    jr      nz, pose_walk$
    ld      a, b
    cp      #22
    jr      nz, pose_pack$
pose_walk$:
    ld      a, 10(ix)
    or      a
    jr      nz, pose_pack$
    bit     2, 8(ix)
    jr      z, pose_pack$
    inc     l
pose_pack$:
    ld      a, l
    cp      #16
    jr      c, pose_flip$
    ld      l, #0
pose_flip$:
    bit     7, 4(ix)
    jr      z, pose_slot$
    set     4, l
pose_slot$:
    ld      a, (s_ev_count)
    rrca
    rrca
    rrca
    or      l
    ld      l, a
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
    ;; Fast path for cached full-height pairs, including the case
    ;; where only the lower half is visible at the top of the field.
    sub     #4
    add     a,a
    ld      e,a
    ld      d,#0
    ld      hl,#_s_plus_en_key
    add     hl,de
    ld      a,(s_pe_cell)
    add     a,a
    add     a,a
    ld      b,a
    ld      a,(s_pe_flip)
    or      b
    ld      b,a
    ld      a,(s_pe_sy8)
    cp      #16
    jr      z,pe_lower_only$
    sub     #32
    cp      #129
    jr      nc,pe_general$
    ld      c,a
    ld      a,(hl)
    cp      #15
    jr      nz,pe_general$
    inc     hl
    ld      a,(hl)
    cp      b
    jr      nz,pe_general$
    inc     hl
    call    pe_lower_cached
    jr      nz,pe_general$
    ld      a,c
    ld      (_g_plus_spr_y),a
    xor     a
    ld      (_g_plus_spr_y+1),a
    ld      a,(s_pe_slot)
    call    _plus_spr_apply
    ld      a,(_g_plus_spr_y)
    add     a,#16
    jr      pe_place_lower$
pe_lower_only$:
    inc     hl
    inc     hl
    call    pe_lower_cached
    jr      nz,pe_general$
    ld      a,(s_pe_slot)
    call    _plus_spr_hide
    xor     a
    ld      (_g_plus_spr_y+1),a
pe_place_lower$:
    ld      (_g_plus_spr_y),a
    ld      a,(s_pe_slot)
    inc     a
    jp      _plus_spr_apply
pe_general$:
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

pe_lower_cached:
    ld      a,(hl)
    cp      #15
    ret     nz
    inc     hl
    inc     b
    inc     b
    ld      a,(hl)
    cp      b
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

;; Walker physics, SDCC call 1. IX points to the 13-byte Enemy.
;; Preserve the caller's IX and keep kind on the stack across map calls.
    .globl _g_en_nx, _g_en_y, _s_lv
    .globl _tile_type, _tile_wall_probe, _is_floor_solid
_en2_walk_z80::
    push ix
    push hl
    pop ix
    push de
    ld hl,(_g_en_nx)
    bit 7,h
    jr z,walk_right_bound
    ld hl,#0
    ld (_g_en_nx),hl
    ld 4(ix),#1
walk_right_bound:
    ld de,(_s_lv+62)
    ld bc,#16
    add hl,bc
    or a
    sbc hl,de
    jr c,walk_motion
    jr z,walk_motion
    ex de,hl
    or a
    sbc hl,bc
    ld (_g_en_nx),hl
    ld 4(ix),#-1
walk_motion:
    pop de
    push de
    ld a,9(ix)
    or d
    jp nz,fall_start
    call enemy_center_col
    dec hl
    dec hl
    ld a,4(ix)
    or a
    jr z,walk_probe
    jp m,walk_probe
    ld bc,#4
    add hl,bc
walk_probe:
    push hl
    ld a,#31
    call enemy_row
    call _tile_type
    pop hl
    cp #1
    jp z,walk_turn
    pop de
    push de
    ld b,a
    ld a,e
    cp #21
    jr nz,walk_wall
    ld a,b
    cp #12
    jp z,walk_turn
    ld a,(_g_en_y)
    and #15
    jr nz,walk_wall
    ld a,#32
    call enemy_row
    call _tile_type
    cp #12
    jr z,walk_turn
walk_wall:
    ld hl,(_g_en_nx)
    ld de,#4
    ld b,#0x82
    ld a,4(ix)
    or a
    jr z,walk_col
    jp m,walk_col
    ld e,#11
    ld b,#0x81
walk_col:
    add hl,de
    call enemy_div8
    ld a,#31
    call walk_side
    jr nz,walk_turn
    ld a,(_g_en_y)
    and #15
    cp #1
    jr nz,walk_head
    ld a,#30
    call walk_side
    jr nz,walk_turn
walk_head:
    ld a,#8
    call enemy_row
    call _tile_wall_probe
    bit 7,a
    jr nz,walk_turn
    ld hl,(_g_en_nx)
    ld 0(ix),l
    ld 1(ix),h
    jr fall_start
walk_turn:
    ld a,4(ix)
    neg
    ld 4(ix),a
    jr fall_start
walk_side:
    push hl
    push bc
    call enemy_row
    call _tile_wall_probe
    pop bc
    pop hl
    and b
    ret

;; E = ((g_en_y + A) >> 4) & 255. Preserve HL and B.
enemy_row:
    ld de,(_g_en_y)
    add a,e
    ld e,a
    jr nc,row_shift
    inc d
row_shift:
    .rept 4
    srl d
    rr e
    .endm
    ld d,#0
    ret
enemy_center_col:
    ld l,0(ix)
    ld h,1(ix)
    ld de,#8
    add hl,de
enemy_div8:
    .rept 3
    sra h
    rr l
    .endm
    ret

_en2_fall_z80::
    push ix
    push hl
    pop ix
    push de
fall_start:
    ld a,7(ix)
    or a
    jr z,fall_air
    ld a,#32
    call enemy_row
    ld a,(_s_lv+53)
    cp e
    jp c,fall_done
    jp z,fall_done
    call enemy_ground
    or a
    jp nz,fall_done
    ld 7(ix),a
    jp fall_done
fall_air:
    ld l,5(ix)
    ld h,6(ix)
    ld de,#24
    add hl,de
    bit 7,h
    jr nz,fall_speed
    ld a,h
    or a
    jr nz,fall_limit
    ld a,l
    cp #121
    jr c,fall_speed
fall_limit:
    ld hl,#120
fall_speed:
    ld 5(ix),l
    ld 6(ix),h
    ld e,2(ix)
    ld d,3(ix)
    add hl,de
    ld 2(ix),l
    ld 3(ix),h
    call enemy_div8
    ld bc,(_g_en_y)
    ld (_g_en_y),hl
    bit 7,6(ix)
    jr nz,fall_done
    ld a,#32
    call enemy_row
    ld a,(_s_lv+53)
    cp e
    jr c,fall_done
    jr z,fall_done
    ;; Compare previous/current top against row*16 - height.
    ex de,hl
    .rept 4
    add hl,hl
    .endm
    ld de,#-32
    add hl,de
    push hl
    or a
    sbc hl,bc
    pop hl
    ;; POP HL preserves the sign flag from SBC.
    jp m,fall_done
    ld de,(_g_en_y)
    ex de,hl
    or a
    sbc hl,de
    jp m,fall_done
    push de
    ld a,#32
    call enemy_row
    call enemy_ground
    pop hl
    or a
    jr z,fall_done
    .rept 3
    add hl,hl
    .endm
    ld 2(ix),l
    ld 3(ix),h
    pop de
    push de
    ld a,e
    ld hl,#-40
    cp #25
    jr z,fall_store
    ld hl,#-96
    cp #28
    jr z,fall_store
    cp #29
    jr z,fall_store
    ld hl,#0
    ld 7(ix),#1
fall_store:
    ld 5(ix),l
    ld 6(ix),h
fall_done:
    pop de
    pop ix
    ret
enemy_ground:
    push de
    call enemy_center_col
    pop de
    xor a
    push af
    inc sp
    ld bc,#0
    push bc
    call _is_floor_solid
    ret

;; Active enemy update. IX = Enemy (13 bytes), IY = Spawn (9 bytes).
;; The active list is in spawn order, which determines who fires first.
    .globl _g_cam_x4, _g_cam_row, _s_px8, _s_py8
    .globl _g_en_view_y, _g_en_overlap, _g_en_jake_x, _g_en_jake_y
    .globl _g_en_dx_jake, _g_en_dx, _g_en_dy, _s_proj, _s_proj_spec
_en2_update::
    push ix
    push iy
    xor a
    ld (_g_en_overlap),a
    ld hl,(_s_px8)
    call enemy_div8
    ld (_g_en_jake_x),hl
    ld hl,(_s_py8)
    call enemy_div8
    ld (_g_en_jake_y),hl
    ld hl,(_g_cam_x4)
    add hl,hl
    add hl,hl
    ld (_g_en_view_x),hl
    ld de,#-78
    add hl,de
    ld (_g_en_act_xmin),hl
    ld hl,(_g_cam_row)
    call ai_mul8
    ld (_g_en_view_y),hl
    ld de,#-132
    add hl,de
    call ai_mul8
    ld (_g_en_act_ymin8),hl
    call _en2_build_active
    or a
    jr z,ai_end
    ld b,a
    ld hl,#_s_en_active
ai_loop:
    ld a,(hl)
    inc hl
    push hl
    push bc
    ld c,a
    ld b,#0
    add a,a
    add a,a
    add a,a
    add a,c
    ld l,a
    ld h,#0xF0
    push hl
    pop iy
    ld h,b
    .rept 4
    add hl,bc
    .endm
    ld de,#_s_enemies
    add hl,de
    push hl
    pop ix
    call ai_one
    pop bc
    pop hl
    djnz ai_loop
ai_end:
    call ai_projectile
    pop iy
    pop ix
    ret
ai_mul8:
    add hl,hl
    add hl,hl
    add hl,hl
    ret

ai_one:
    ld l,2(ix)
    ld h,3(ix)
    call enemy_div8
    ld (_g_en_y),hl
    ex de,hl
    ld hl,(_g_en_jake_y)
    or a
    sbc hl,de
    ld (_g_en_dy),hl
    ld hl,(_g_en_jake_x)
    ld e,0(ix)
    ld d,1(ix)
    or a
    sbc hl,de
    ld (_g_en_dx_jake),hl
    ld de,#15
    add hl,de
    ld a,h
    or a
    jr nz,ai_alive
    ld a,l
    cp #31
    jr nc,ai_alive
    ld hl,(_g_en_dy)
    ld de,#29
    add hl,de
    ld a,h
    or a
    jr nz,ai_alive
    ld a,l
    cp #61
    jr nc,ai_alive
    ld a,#1
    ld (_g_en_overlap),a
ai_alive:
    ld a,10(ix)
    or a
    jp nz,ai_dead
    call ai_range
    push af
    push af
    ld a,9(ix)
    or a
    jr z,ai_motion
    dec 9(ix)
    cp #17
    call z,ai_fire
    pop af
    jr ai_stop
ai_motion:
    pop af
    or a
    jr nz,ai_stop
    ld a,5(iy)
    .rept 3
    srl a
    .endm
    bit 7,4(ix)
    jr z,ai_delta
    neg
    jr ai_delta
ai_stop:
    xor a
ai_delta:
    ld l,a
    add a,a
    sbc a,a
    ld h,a
    ld (_g_en_dx),hl
    ld e,0(ix)
    ld d,1(ix)
    add hl,de
    ld (_g_en_nx),hl
    pop de                  ;; D = in_range
    ld a,4(iy)
    cp #22
    jr z,ai_static_gravity
    cp #30
    jr z,ai_spider_call
    ld a,5(iy)
    or a
    jr z,ai_stationary
    ld a,4(iy)
    cp #19
    jr z,ai_bird_call
    and #0xFE
    cp #8
    jr z,ai_ledge_call
    ld e,4(iy)
    push ix
    pop hl
    call _en2_walk_z80
    jr ai_tick
ai_stationary:
    call ai_face_static
ai_static_gravity:
    ld a,5(iy)
    or a
    jr nz,ai_tick
    ld a,4(iy)
    cp #8
    jr z,ai_tick
    cp #19
    jr z,ai_egg_call
    ld e,a
    push ix
    pop hl
    call _en2_fall_z80
    jr ai_tick
ai_spider_call:
    call ai_spider
    jr ai_tick
ai_ledge_call:
    call ai_ledge
    jr ai_tick
ai_bird_call:
    call ai_bird
ai_egg_call:
    call ai_egg
ai_tick:
    inc 8(ix)
    ret


ai_dead:
    dec a
    ret nz
    ld de,#3
    bit 7,4(ix)
    jr z,ai_dead_x
    ld de,#-3
ai_dead_x:
    call ai_add_x
    ld l,5(ix)
    ld h,6(ix)
    ld de,#24
    add hl,de
    ld 5(ix),l
    ld 6(ix),h
    ld e,2(ix)
    ld d,3(ix)
    add hl,de
    ld 2(ix),l
    ld 3(ix),h
    call enemy_div8
    ld de,#-181
    add hl,de
    ld de,(_g_en_view_y)
    or a
    sbc hl,de
    ret m
    ld 10(ix),#2
    ret
ai_add_x:
    ld l,0(ix)
    ld h,1(ix)
    add hl,de
    ld 0(ix),l
    ld 1(ix),h
    ret

;; B = negative Y reach, C = inclusive Y span, DE = X reach.
ai_range:
    ld a,4(iy)
    cp #31
    jr z,ai_close
    ld bc,#0xA0B4
    ld de,#160
    cp #26
    jr z,ai_test
    cp #4
    jr z,ai_shooter
    cp #17
    jr z,ai_shooter
    cp #21
    jr z,ai_shooter
    cp #23
    jr nz,ai_out
ai_shooter:
    ld c,#170
    ld a,8(iy)
    cp #10
    jr z,ai_test
    ld a,4(iy)
    ld bc,#0x3C50
    ld e,#40
    cp #4
    jr z,ai_test
    ld bc,#0x1E28
    cp #21
    jr z,ai_test
    ld e,#80
    cp #23
    jr nz,ai_test
    ld c,#50
ai_test:
    ld hl,(_g_en_dy)
    ld a,l
    add a,b
    ld l,a
    ld a,h
    adc a,#0
    or a
    jr nz,ai_out
    ld a,c
    cp l
    jr c,ai_out
    ld hl,(_g_en_dx_jake)
    dec de
    add hl,de
    ex de,hl
    add hl,hl
    or a
    sbc hl,de
    jr c,ai_out
    call ai_face
    ld a,9(ix)
    or a
    jr nz,ai_in
    call ai_busy
    ld 9(ix),#1
    jr nz,ai_in
    ld 9(ix),#28
ai_in:
    ld a,#1
    ret
ai_out:
    xor a
    ret
ai_close:
    ld hl,(_g_en_dx_jake)
    ld de,#12
    add hl,de
    ld a,h
    or a
    jr nz,ai_out
    ld a,l
    cp #25
    jr nc,ai_out
    ld hl,(_g_en_dy)
    ld de,#19
    add hl,de
    bit 7,h
    jr nz,ai_above
    ld a,h
    or a
    jr nz,ai_out
    ld a,l
    cp #30
    jr nc,ai_out
    ld 9(ix),#2
    jr ai_in
ai_above:
    ld de,#31
    add hl,de
    bit 7,h
    call nz,ai_face
    xor a
    ret
ai_face:
    ld a,(_g_en_dx_jake+1)
    rlca
    sbc a,a
    or #1
    ld 4(ix),a
    ret
ai_busy:
    ld a,(_s_proj+9)
    or a
    ret nz
    ld a,(_s_proj+13)
    or a
    ret

ai_fire:
    call ai_busy
    ret nz
    ld b,8(iy)
    ld a,4(iy)
    cp #26
    jr nz,ai_cop
    ld b,#250
ai_cop:
    cp #4
    jr nz,ai_spec
    ld b,#251
ai_spec:
    ld hl,#_s_proj_spec
    ld de,#7
ai_find:
    ld a,(hl)
    or a
    jr z,ai_found
    cp b
    jr z,ai_found
    add hl,de
    jr ai_find
ai_found:
    inc hl
    ld a,(hl)
    ld (_s_proj+9),a
    ld b,a
    inc hl
    ld a,(hl)
    ld (_s_proj+10),a
    inc hl
    ld a,(hl)
    ld (_s_proj+11),a
    inc hl
    ld e,(hl)
    ld d,#0
    inc hl
    ld a,(hl)
    ld (_s_proj+12),a
    inc hl
    ld a,(hl)
    ld (_s_proj+14),a
    ld hl,(_g_en_y)
    add hl,de
    call ai_mul8
    ld (_s_proj+2),hl
    ld hl,#0
    ld (_s_proj+7),hl
    ld a,#16
    ld (_s_proj+13),a
    ld de,#32
    bit 7,4(ix)
    jr z,ai_launch
    ld l,#240
    dec h
    ld de,#-32
ai_launch:
    ld (_s_proj+5),de
    ld a,b
    cp #27
    ld a,#8
    ld de,#16
    jr nz,ai_origin
    ld a,#16
    ld e,#8
ai_origin:
    ld (_s_proj+4),a
    add hl,de
    ld e,0(ix)
    ld d,1(ix)
    add hl,de
    ld (_s_proj),hl
    ret


ai_face_static:
    ld hl,(_g_en_dy)
    ld de,#24
    add hl,de
    ld a,h
    or a
    jr nz,ai_idle
    ld a,l
    cp #57
    jr nc,ai_idle
    ld hl,(_g_en_dx_jake)
    ld de,#16
    add hl,de
    ld a,h
    or a
    jp nz,ai_face
    ld a,l
    cp #33
    ret c
    jp ai_face
ai_idle:
    ld a,8(ix)
    and #127
    ret nz
ai_turn:
    ld a,4(ix)
    neg
    ld 4(ix),a
    ret

ai_spider:
    bit 7,4(ix)
    jr nz,ai_up
    ld a,7(ix)
    cp #25
    jr c,ai_delay
    ld a,#48
    call enemy_row
    ld a,(_s_lv+53)
    cp e
    jr c,ai_reverse
    jr z,ai_reverse
    push de
    call enemy_center_col
    pop de
    call _tile_type
    or a
    jr nz,ai_reverse
    ld de,#16
    jr ai_climb
ai_reverse:
    ld 4(ix),#-1
    ld 7(ix),#1
    ret
ai_delay:
    inc 7(ix)
    ret
ai_up:
    ld a,7(ix)
    cp #10
    jr c,ai_delay
    ld l,2(ix)
    ld h,3(ix)
    ld e,2(iy)
    ld d,3(iy)
    or a
    sbc hl,de
    jr z,ai_top
    jp p,ai_rise
ai_top:
    ld 2(ix),e
    ld 3(ix),d
    ld 4(ix),#1
    ld 7(ix),#1
    ret
ai_rise:
    ld de,#-16
ai_climb:
    ld l,2(ix)
    ld h,3(ix)
    add hl,de
    ld 2(ix),l
    ld 3(ix),h
    ret

ai_ledge:
    ld 7(ix),#1
    xor a
    ld 5(ix),a
    ld 6(ix),a
    ld hl,(_g_en_nx)
    bit 7,4(ix)
    jr nz,ai_ledge_col
    ld de,#16
    add hl,de
ai_ledge_col:
    call enemy_div8
    ld a,h
    or a
    jp nz,ai_turn
    ld a,(_s_lv+52)
    cp l
    jp c,ai_turn
    jp z,ai_turn
    ld a,#28
    call enemy_row
    ld a,(_s_lv+53)
    cp e
    jp c,ai_turn
    jp z,ai_turn
    call _tile_type
    cp #11
    jp nz,ai_turn
    ld hl,(_g_en_nx)
    ld 0(ix),l
    ld 1(ix),h
    ret

ai_bird:
    ld 7(ix),#1
    ld l,0(ix)
    ld h,1(ix)
    ld de,#24
    bit 7,4(ix)
    jr z,ai_bird_col
    ld de,#-8
ai_bird_col:
    add hl,de
    call enemy_div8
    ld a,#32
    call enemy_row
    call _tile_type
    cp #1
    call nz,ai_turn
    ld l,5(ix)
    ld h,6(ix)
    bit 7,4(ix)
    jr nz,ai_left
    ld de,#10
    add hl,de
    ld a,l
    sub #49
    ld a,h
    sbc a,#0
    jp m,ai_bird_speed
    ld hl,#48
    jr ai_bird_speed
ai_left:
    ld de,#-10
    add hl,de
    ld a,l
    add a,#48
    ld a,h
    adc a,#0
    jp p,ai_bird_speed
    ld hl,#-48
ai_bird_speed:
    ld 5(ix),l
    ld 6(ix),h
    call enemy_div8
    sra h
    rr l
    ex de,hl
    jp ai_add_x
ai_egg:
    call ai_busy
    ret nz
    ld hl,(_g_en_dy)
    ld de,#60
    add hl,de
    ld a,h
    or a
    ret nz
    ld a,l
    cp #161
    ret nc
    ld hl,(_g_en_dx_jake)
    ld de,#44
    add hl,de
    ld a,h
    or a
    ret nz
    ld a,l
    cp #89
    ret nc
    ld hl,#0x0D0A
    ld (_s_proj+9),hl
    ld hl,#0x0D00
    ld (_s_proj+11),hl
    ld hl,#0x0414
    ld (_s_proj+13),hl
    ld a,#8
    ld (_s_proj+4),a
    ld hl,#0
    ld (_s_proj+5),hl
    ld l,#64
    ld (_s_proj+7),hl
    ld l,0(ix)
    ld h,1(ix)
    ld de,#4
    add hl,de
    ld (_s_proj),hl
    ld hl,(_g_en_y)
    ld e,#19
    add hl,de
    call ai_mul8
    ld (_s_proj+2),hl
    ret

ai_projectile:
    ld hl,#_s_proj+13
    ld a,(hl)
    or a
    jr z,ai_proj_active
    dec (hl)
ai_proj_active:
    ld a,(_s_proj+9)
    or a
    ret z
    ld hl,(_s_proj+5)
    call enemy_div8
    ld de,(_s_proj)
    add hl,de
    ld (_s_proj),hl
    ld hl,(_s_proj+2)
    ld de,(_s_proj+7)
    add hl,de
    ld (_s_proj+2),hl
    call enemy_div8
    ld (_g_en_y),hl
    cp #10
    jr z,ai_bounds
    cp #27
    jr z,ai_bounds
    ld a,(_s_proj+5)
    or a
    jr z,ai_bounds
    jp m,ai_acc_left
    cp #96
    jr nc,ai_bounds
    add a,#5
    jr ai_acc_store
ai_acc_left:
    cp #161
    jr c,ai_bounds
    sub #5
ai_acc_store:
    ld (_s_proj+5),a
ai_bounds:
    ld de,(_g_en_view_y)
    or a
    sbc hl,de
    ld de,#16
    add hl,de
    ld a,h
    or a
    jr nz,ai_expire
    ld a,l
    cp #177
    jr nc,ai_expire
    ld hl,(_s_proj)
    add hl,de
    ld de,(_g_en_view_x)
    or a
    sbc hl,de
    ld a,h
    or a
    jr nz,ai_expire
    ld a,l
    cp #193
    ret c
ai_expire:
    xor a
    ld (_s_proj+9),a
    ret
