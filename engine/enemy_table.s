;; ============================================================
;; enemy_table.s - Taula de salts fixa al Banc C6 (walkers L1)
;; ------------------------------------------------------------
;; S'enllaca PRIMER del modul C6 (@0x5A00, darrere les dades):
;; 8 slots de 3 bytes (jp) a adreces FIXES per sempre
;; (0x5A00+3k). El resident hi crida via call_banked(0xC6, slot).
;; Slots: 0 update, 1 restore, 2 draw, 3 init, 4/5 hit, 6 dispatcher
;; (room_exit o HUD copy), 7 spr_key (M1). Afegir al FINAL.
;; (init restaurat 10/26: sense crt0 al banc, els inicialitzadors
;; statics NO arriben a _DATA (el blob es packed); en2_init omple
;; l'spawn a runtime, 1 crida post-carrega.)
;; ============================================================
    .module enemy_table
    .optsdcc -mz80 sdcccall(1)

    .globl _en2_update
    .globl _en2_restore
    .globl _en2_draw
    .globl _en2_init
    .globl _en2_check_player_hit
    .globl _en2_check_crate_hit
    .globl _en2_room_exit
    .globl _en2_flip_cell, _bc_c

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
    jp      _en_dispatch6           ;; slot 6 -> 0x5A12 (room_exit o HUD copy)
_en_sprkey::
    jp      _spr_key_ops            ;; slot 7 -> 0x5A15 (M1: dirty-flag)

;; ============================================================
;; M1-HUD: dispatcher del slot 6. El HUD (banc C1) crida aquest slot amb
;; _bc_b = 0xA5 per copiar el HUD des de la pagina oposada; enemy_room_exit
;; hi arriba amb _bc_b = part alta de la coordenada (0 o 0xFF), mai 0xA5.
;; ============================================================
_en_dispatch6:
    ld      a, (_bc_b)
    cp      #0xA5
    jp      z, _hud_copy
    jp      _en2_room_exit

;; ============================================================
;; _hud_copy: copia el HUD (2 files x 8 blocs de 2 KB) des de la pagina
;; oposada. IX = base de la pagina font (0x80/0xC0) | offset en paraules
;; (0..0x3FF). El desti es la pagina actual amb g_vram_start. S'executa
;; amb C6 mapejat (call_banked); retorna directament a banked_ret$.
;; ============================================================
_hud_copy:
    push    ix
    pop     hl                  ;; H = base font + off>>8, L = off&0xFF
    ld      a, h
    and     #0xFC
    ld      b, a                ;; B = base de la pagina font
    ld      a, h
    and     #0x03
    ld      h, a                ;; HL = offset (0..0x3FF)
    ld      de, #800
    add     hl, de
    ld      a, h
    and     #0x03
    ld      h, a
    add     hl, hl
    ld      a, b
    add     a, h
    ld      h, a                ;; HL = src20
    push    hl                  ;; (SP) = src20
    ;; desti: base de la pagina oposada + g_vram_start
    ld      a, b
    cp      #0x80
    ld      a, #0xC0
    jr      z, hc_dstbase$
    ld      a, #0x80
hc_dstbase$:
    ld      b, a
    ld      hl, (_g_vram_start)
    ld      de, #800
    add     hl, de
    ld      a, h
    and     #0x03
    ld      h, a
    add     hl, hl
    ld      a, b
    add     a, h
    ld      h, a                ;; HL = dst20
    ex      de, hl              ;; DE = dst20
    pop     hl                  ;; HL = src20
    push    de
    push    hl
    call    hc_scroll_edge$
    ld      a, #1
    call    hc_copy8$           ;; fila 20
    pop     hl
    pop     de
    ld      bc, #80
    add     hl, bc
    res     3, h
    ex      de, hl
    add     hl, bc
    res     3, h
    ex      de, hl
    xor     a
    jp      hc_copy8$           ;; fila 21

;; La zona negra del HUD anterior encara cobreix la interseccio
;; quan el seu origen es desplaca nomes 1 o 2 caracters.
hc_scroll_edge$:
    push    hl
    ld      hl, (_bc_c)
    ld      a, h
    cp      #4
    jr      nc, hc_edge_none$
    push    de
    ex      de, hl
    ld      hl, (_g_vram_start)
    ld      bc, #2
    add     hl, bc
    or      a
    sbc     hl, de
    pop     de
    ld      a, h
    and     #3
    jr      nz, hc_edge_none$
    ld      a, l
    cp      #5
    jr      nc, hc_edge_none$
    sub     #2
    jr      hc_edge_save$
hc_edge_none$:
    xor     a
hc_edge_save$:
    ld      (s_hud_edge), a
    pop     hl
    ret

hc_copy8$:
    ld      c, a
    ld      a, h
    and     #0x07
    cp      #0x07
    jr      nz, hc_chk_de$
    ld      a, l
    cp      #0xB1
    jp      nc, hc_wrap$
hc_chk_de$:
    ld      a, d
    and     #0x07
    cp      #0x07
    jr      nz, hc_fast$
    ld      a, e
    cp      #0xB1
    jp      nc, hc_wrap$
hc_fast$:
    ld      a, (s_hud_edge)
    or      a
    jr      z, hc_full$
    ld      a, c
    or      a
    push    af
    call    nz, hc_edges$
    ld      b, #6
    call    hc_c8_loop$
    pop     af
    ret     nz
    jr      hc_edges$
hc_full$:
    ld      b, #8
hc_c8_loop$:
    push    bc
    ld      bc, #80
    ldir
    ld      bc, #0x7B0          ;; seguent bloc (0x800 - 80)
    call    hc_advance$
    pop     bc
    djnz    hc_c8_loop$
    ret

;; Pinta 4 bytes negres a cada extrem nou, inclos si dx es 1.
hc_edges$:
    push    de
    ld      a, (s_hud_edge)
    rlca
    jr      c, hc_edge_first$
    ex      de, hl
    ld      bc, #76
    add     hl, bc
    ex      de, hl
hc_edge_first$:
    call    hc_edge_black$
    ld      a, d
    add     a, #8
    ld      d, a
    call    hc_edge_black$
    pop     de
    ld      bc, #0x1000
    jr      hc_advance$

hc_edge_black$:
    ld      a, #0xCF
    .rept 3
    ld      (de), a
    inc     de
    .endm
    ld      (de), a
    dec     de
    dec     de
    dec     de
    ret

;; Copia directa amb wrap independent a font i desti. Cada tros
;; acaba al primer limit del ring o al final de la scanline.
hc_wrap$:
    ld      b, #8
hc_wrap_line$:
    push    bc
    push    hl
    push    de
    ld      a, h
    ld      (s_hud_raster), a
    ld      a, #80
hc_chunk$:
    push    af
    ld      c, a
    ld      b, #0
    ld      a, h
    and     #7
    cp      #7
    jr      nz, hc_dst_limit$
    ld      a, l
    neg
    jr      z, hc_dst_limit$
    cp      c
    jr      nc, hc_dst_limit$
    ld      c, a
hc_dst_limit$:
    ld      a, d
    and     #7
    cp      #7
    jr      nz, hc_chunk_copy$
    ld      a, e
    neg
    jr      z, hc_chunk_copy$
    cp      c
    jr      nc, hc_chunk_copy$
    ld      c, a
hc_chunk_copy$:
    ld      a, c
    ldir
    ld      c, a
    ld      a, (s_hud_raster)
    ld      b, a
    xor     h
    and     #8
    jr      z, hc_chunk_dst$
    ld      a, h
    sub     #8
    ld      h, a
hc_chunk_dst$:
    ld      a, b
    xor     d
    and     #8
    jr      z, hc_chunk_done$
    ld      a, d
    sub     #8
    ld      d, a
hc_chunk_done$:
    pop     af
    sub     c
    jr      nz, hc_chunk$
    pop     de
    pop     hl
    ld      bc, #0x0800
    call    hc_advance$
    pop     bc
    djnz    hc_wrap_line$
    ret

hc_advance$:
    add     hl, bc
    ex      de, hl
    add     hl, bc
    ex      de, hl
    ret


;; ============================================================
;; M1: la LUT de H-Flip ELIMINADA. El gir Mode 0 es un swap de pixels
;; interleaved: flip(b) = ((b & 0x55) << 1) | ((b & 0xAA) >> 1) —
;; EXACTAMENT la formula que en2_init_lut precomputava a la LUT. La
;; formula s'inline dins el bucle per estalviar CALL/RET per byte sense
;; reservar una LUT de 256 B; el codi C6 conserva el marge al pool.
;; ============================================================
_en2_flip_cell::
    ld      bc, #14                 ;; offset al parell 7 (últim parell de la fila 0)
    add     hl, bc
    ld      a, #32                  ;; 32 files
1$:
    push    af                      ;; desa comptador de files (segur amb ISR)
    ld      a, #8                   ;; M1: 8 parells per fila en LOOP (abans
    push    af                      ;; .rept 8: -75 B de pak; el flip omple la
2$:                                 ;; cache (cami fred), no es cami calent
    ld      a, (hl)                 ;; màscara font
    ld      b, a
    and     #0x55
    add     a, a
    ld      c, a
    ld      a, b
    and     #0xAA
    rrca
    or      c
    ld      (de), a
    inc     de
    inc     hl
    ld      a, (hl)                 ;; imatge font
    ld      b, a
    and     #0x55
    add     a, a
    ld      c, a
    ld      a, b
    and     #0xAA
    rrca
    or      c
    ld      (de), a
    inc     de
    dec     hl
    dec     hl
    dec     hl                      ;; HL = màscara del parell anterior
    pop     af                      ;; comptador de parells via pila (A queda
    dec     a                       ;; lliure dins del parell per la dansa)
    push    af
    jr      nz, 2$
    pop     af                      ;; neteja el comptador de parells (=0)

    ;; Avança HL de (src - 2) a (src + 16 + 14) = +32
    ld      a, #32
    add     a, l
    ld      l, a
    jr      nc, 3$
    inc     h
3$:
    pop     af
    dec     a
    jr      nz, 1$
    ret

;; ============================================================
;; M1: _spr_key_ops (slot 7 -> 0x5A15). Dirty-flag del
;; sprite_restore_player (disseny i analisi al CHANGELOG 20/11: en C
;; costava +223 B al bucle de main() per re-flow de l'allocator).
;;
;; bc_a = 0 (check, ABANS dels restores): compara POSICIO de pantalla
;;   i SENTIT del frame amb la clau desada d'AQUESTA pagina ->
;;   _s_spr_clean = 1 si res no ha canviat. L'ANIM NO es compara aqui
;;   (encara no s'ha seleccionat: seria stale): el compare d'anim el
;;   fa el C al draw site (s_mn_cur fresc) via l'heal tarda. Aixo
;;   arregla el bug de test real 20/11: caminant amb la camera fent
;;   tracking 1:1 la dsx es CONSTANT -> la clau de posicio coincidia
;;   amb el darrer frame de caminar -> les pagines congelaven poses
;;   diferents del cicle i les intercalaven (parpalleig).
;;   Guards: mn_move/mn_jump != 0. La resta d'estats (dying/dazed/
;;   dance/crouch/carry/climb) tenen anims DIFFERENTS -> el compare
;;   d'anim del draw site els captura i fa l'heal tarda.
;; bc_a = 1 (save, just despres del draw del jugador): desa la clau.
;;
;; Clau: k0 = dsx.lo | dsy.lo<<8; k1 = face (u16, hi = 0)
;; ============================================================
    .globl _bc_a
    .globl _bc_b
    .globl _g_vram_start
    .globl _s_mn_move, _s_mn_jump, _s_mn_page_dx, _s_mn_page_dy, _s_back_page
    .globl _s_carry_kind, _s_carry_drawn
    .globl _g_popup_timer, _g_popup_drawn, _g_mag_elevators
    .globl _s_invuln_timer, _s_dazed_timer, _s_dying_timer, _s_dance_timer
    .globl _g_en_overlap
    .globl _s_proj, _g_en_jake_x, _g_en_jake_y
    .globl _s_mn_dsx, _s_mn_dsy, _g_face
    .globl _s_spr_last_k0, _s_spr_last_k1, _s_spr_clean
    .globl _s_enemies, _g_en_view_x
    .globl _s_en_visible, _en2_build_visible

_spr_key_ops::
    ld      a, (_bc_a)
    or      a
    jp      nz, sk_save$

    ;; ---- mode 0: check ----
    ld      hl, #_s_spr_clean
    ld      (hl), #0x00
    ld      a, (_s_mn_move)
    or      a
    ret     nz
    ld      a, (_s_mn_jump)
    or      a
    ret     nz
    ;; M1 v4: guard de SCROLL. Amb scroll el frame te DUES bases (cam -
    ;; page_dx pels restores, cam pel draw) i l'heal tarda restauraria amb
    ;; la base del draw = adreça equivocada -> artefacte congelat a l'aturar
    ;; (vist en test real 20/11). Amb scroll: flux original (dirty).
    ld      a, (_s_mn_page_dx)
    or      a
    ret     nz
    ld      a, (_s_mn_page_dy)
    or      a
    ret     nz
    ;; M1 v5: guard de CARRY. Amb una caixa (o globus/paraigues) activa, o
    ;; encara dibuixada a alguna pagina (carry_abort posa s_carry_kind=0 abans
    ;; que una o totes dues pagines facin el restore LIFO), cal restaurar
    ;; Jake abans de carry_restore o el _s_player_bg sobreescriu la linia inferior.
    ld      hl, (_s_carry_drawn)
    ld      a, (_s_carry_kind)
    or      l
    or      h
    ret     nz
    ;; M1 v10c: guard de popup / bombolles. Si un popup o bombolla es actiu
    ;; o dibuixat a qualsevol pagina, cal restaurar Jake (LIFO) abans que
    ;; moving_popup_restore() i moving_draw() desin s_popup_bg.
    ld      hl, (_g_popup_drawn)
    ld      a, (_g_popup_timer)
    or      l
    or      h
    ret     nz
    ;; M1 v10d: guard d'ascensors/premses/bastides (LIFO, 0 B a C1 i _CODE).
    ld      hl, #(_g_mag_elevators + 10)
    ld      de, #15
    ld      b, #8
sk_mov_lp$:
    ld      a, (hl)
    inc     hl
    or      (hl)
    ret     nz
    add     hl, de
    djnz    sk_mov_lp$
    ;; M1 v10: amb invulnerabilitat (parpalleig), mareig (estrelletes), mort o
    ;; ball actius, cal flux complet perquè no quedi un segon Jake al fons.
    ld      hl, (_s_dazed_timer)    ;; L = s_dazed_timer, H = s_dying_timer
    ld      a, (_s_invuln_timer)
    or      l
    or      h
    ld      hl, #_s_dance_timer
    or      (hl)
    ret     nz
    ;; M1 v6: guard d'enemics sobre Jake. en2_update marca _g_en_overlap si un
    ;; enemic trepitja la caixa del Jake; llavors cal el flux original
    ;; (restore+blit) o el save/restore creuat deixa l'error persistent al
    ;; lloc de la colisio (vist en test real 21/11). Cost: 1 byte, no un
    ;; recorregut de 26 enemics al frame quiet.
    ld      a, (_g_en_overlap)
    or      a
    ret     nz
    ;; M1 v10b: mentre hi hagi un projectil actiu (kind != 0) o encara
    ;; dibuixat a qualsevol de les dues pagines (drawn_row_count[0..1] != 0
    ;; fins que en2_restore el netegi), cal flux complet per evitar que
    ;; _s_player_bg capturi una bala al passar sobre en Jake ajupit.
    ld      a, (_s_proj + 9)        ;; kind (0 = inactiu)
    ld      hl, (_s_proj + 17)      ;; drawn_row_count[0..1]
    or      l
    or      h
    ret     nz
spk_proj_ok$:
    ;; pagina -> DE = page*2
    ld      a, (_s_back_page)
    add     a, a
    ld      e, a
    ld      d, #0x00
    ;; k0 (posicio de pantalla)
    ld      hl, #_s_spr_last_k0
    add     hl, de
    ld      a, (_s_mn_dsx + 0)
    cp      (hl)
    ret     nz
    inc     hl
    ld      a, (_s_mn_dsy + 0)
    cp      (hl)
    ret     nz
    ;; k1 (sentit del frame)
    ld      a, (_g_face)
    ld      hl, #_s_spr_last_k1
    add     hl, de
    cp      (hl)
    ret     nz
    ;; posicio i sentit iguals: el draw site decideix amb l'anim
    ld      hl, #_s_spr_clean
    inc     (hl)
    ret

    ;; ---- mode 1: save ----
sk_save$:
    ld      a, (_s_back_page)
    add     a, a
    ld      e, a
    ld      d, #0x00
    ld      hl, #_s_spr_last_k0
    add     hl, de
    ld      a, (_s_mn_dsx + 0)
    ld      (hl), a
    inc     hl
    ld      a, (_s_mn_dsy + 0)
    ld      (hl), a
    ld      a, (_g_face)
    ld      hl, #_s_spr_last_k1
    add     hl, de
    ld      (hl), a
    inc     hl
    ld      (hl), #0x00
    ret

;; ============================================================
;; Broadphase ASM per a en2_draw. Mantem exactament el filtre C:
;;   dead != 2, slot[page] < 0 i (u16)(x - view_x + 15) < 175.
;; Sortida: A = nombre de candidats, indices a _s_en_visible.
;; El scratch va dins l'area CODE perquè C6 te el DATA praticament ple.
;; ============================================================
_s_en_visible:
    .ds     32

    .globl _g_en_act_xmin, _g_en_act_ymin8
;; SDCCCALL(1): A = primer index, retorna A = index actiu o 26.
;; Spawn[26] ocupa 0x4B14..0x4BFD. Les restes son de 16 bits sense signe.
_en2_next_active::
    cp      #26
    ret     nc
    ld      c, a
    add     a, a
    add     a, a
    add     a, a
    add     a, c
    add     a, #0x14
    ld      l, a
    ld      h, #0x4B
    ld      de, (_g_en_act_xmin)
next_x$:
    ld      a, (hl)
    sub     e
    ld      b, a
    inc     l
    ld      a, (hl)
    sbc     a, d
    jr      z, check_y$
    dec     a
    jr      nz, skip_x$
    ld      a, b
    cp      #45                 ;; 0x012C = 300 inclos
    jr      nc, skip_x$
check_y$:
    push    de
    ld      de, (_g_en_act_ymin8)
    inc     l
    ld      a, (hl)
    sub     e
    ld      b, a
    inc     l
    ld      a, (hl)
    sbc     a, d
    pop     de
    cp      #14
    jr      c, found$
    jr      nz, skip_y$
    ld      a, b
    cp      #17                 ;; 0x0E10 = 450 * 8 inclos
    jr      c, found$
skip_y$:
    dec     l
    dec     l
skip_x$:
    inc     c
    ld      a, l
    add     a, #8
    ld      l, a
    cp      #0xFE
    jr      nz, next_x$
found$:
    ld      a, c
    ret

s_hud_edge: .db 0
s_hud_raster: .db 0

;; Parametres del hit-check a l'scratch de CODE (DATA de C6 esta ple).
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

;; Recorre X abans de mirar l'estat i el slot. El rang vertical
;; en subpixels és [view_y*8-248, view_y*8+1280).
    .globl _g_en_view_y
_en2_build_visible::
    push iy
    ld iy,#_s_en_visible
    ld hl,(_g_en_view_y)
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,#-248
    add hl,de
    ld (ev_ymin+1),hl
    ld hl,(_g_en_view_x)
    ld de,#-15
    add hl,de
    ex de,hl
    ld hl,#_s_enemies
    ld c,#0
ev_loop:
    ld a,(hl)
    sub e
    ld b,a
    inc hl
    ld a,(hl)
    sbc a,d
    jr nz,ev_skip
    ld a,b
    cp #175
    jr nc,ev_skip
    push hl
    push de
    inc hl
ev_ymin:
    ld de,#0
    ld a,(hl)
    sub e
    ld b,a
    inc hl
    ld a,(hl)
    sbc a,d
    cp #6
    jr nc,ev_miss
    cp #5
    jr nz,ev_within
    ld a,b
    cp #248
    jr nc,ev_miss
ev_within:
    ld de,#7
    add hl,de
    ld a,(hl)
    cp #2
    jr z,ev_miss
    inc hl
    ld a,(_bc_a)
    or a
    jr z,ev_slot
    inc hl
ev_slot:
    bit 7,(hl)
    jr z,ev_miss
    ld 0(iy),c
    inc iy
ev_miss:
    pop de
    pop hl
ev_skip:
    ld a,l
    add a,#12
    ld l,a
    jr nc,ev_next
    inc h
ev_next:
    inc c
    ld a,c
    cp #26
    jr nz,ev_loop
    push iy
    pop hl
    pop iy
    ld a,l
    sub #<_s_en_visible
    ret


;; ============================================================
;; Hit-box ASM per a en2_hit_box. Entrades via s_hit_*:
;;   xmin, xw, ymin, ymax, use_he. No toca bc_*.
;; Sortida: A=index (0..25) o FF. Mante exactement el filtre C.
;; ============================================================
    .globl _en2_hit_box_fast
    .globl _s_hit_xmin, _s_hit_xw, _s_hit_ymin, _s_hit_ymax, _s_hit_use_he
    .globl _s_enemies
_en2_hit_box_fast::
    ld c,#0
    ld hl,#_s_enemies
    ld de,(_s_hit_xmin)
hit_scan:
    ld a,(hl)
    sub e
    ld b,a
    inc hl
    ld a,(hl)
    sbc a,d
    jp nz,hit_skip
    ld a,(_s_hit_xw)
    cp b
    jp c,hit_skip
    jp z,hit_skip
    push de
    push hl
    ld de,#9
    add hl,de
    ld a,(hl)
    or a
    jr nz,hit_next
    ld a,c
    add a,a
    add a,a
    add a,a
    add a,c
    add a,#0x18
    ld l,a
    ld h,#0x4b
    ld a,(hl)
    cp #8
    jr z,hit_next
    ld b,a
    ld e,#16
    ld a,(_s_hit_use_he)
    or a
    jr z,hit_top
    ld a,b
    ld e,#22
    cp #24
    jr z,hit_top
    cp #29
    jr z,hit_top
    cp #30
    jr z,hit_top
    ld e,#14
    cp #25
    jr z,hit_top
    cp #28
    jr z,hit_top
    ld e,#16
    cp #19
    jr z,hit_top
    ld e,#4
    cp #4
    jr z,hit_top
    ld e,#2
hit_top:
    ld d,#0
    pop hl
    push hl
    inc hl
    ld a,(hl)
    inc hl
    ld h,(hl)
    ld l,a
    .rept 3
    sra h
    rr l
    .endm
    push hl
    add hl,de
    ld de,(_s_hit_ymax)
    call hit_lt
    pop hl
    jr nc,hit_next
    ld de,#32
    add hl,de
    ld de,(_s_hit_ymin)
    call hit_lt
    jr nc,hit_found
hit_next:
    pop hl
    pop de
hit_skip:
    ld a,l
    add a,#12
    ld l,a
    jr nc,hit_index
    inc h
hit_index:
    inc c
    ld a,c
    cp #26
    jp c,hit_scan
    ld a,#255
    ret
hit_found:
    pop hl
    pop de
    ld a,c
    ret
hit_lt:
    ld a,h
    xor d
    and #128
    jr nz,hit_sign
    sbc hl,de
    ret
hit_sign:
    ld a,h
    rla
    ret

;; Clip in screen-relative coordinates, then convert the clipped ends
;; back to world coordinates. BC returns extent (B) and source skip (C).
    .globl _en2_clip_box, _en2_blit_full
    .globl _g_en_clip_x0, _g_en_clip_x1, _g_en_clip_y0, _g_en_clip_y1
    .globl _g_en_start_byte, _g_en_start_row
    .globl _g_moving_dst, _g_moving_background, _g_moving_sprite
    .globl _g_moving_span, _g_moving_rows, _moving_blit_box
    .globl _en2_cell, _en2_cell_miss, _s_cache_who
_en2_clip_box::
    push ix
    ld ix,#0
    add ix,sp
    ld b,4(ix)
    ld de,(_g_en_view_x)
    call ec_axis
    jr c,ec_empty
    ld (_g_en_clip_x0),hl
    ld (_g_en_clip_x1),de
    srl c
    srl b
    jr z,ec_empty
    ld (_g_en_start_byte),bc
    ld l,5(ix)
    ld h,6(ix)
    ld b,7(ix)
    ld de,(_g_en_view_y)
    call ec_axis
    jr c,ec_empty
    ld (_g_en_clip_y0),hl
    ld (_g_en_clip_y1),de
    ld (_g_en_start_row),bc
    ld a,#1
    jr ec_done
ec_empty:
    xor a
ec_done:
    pop ix
    pop hl
    pop bc
    pop bc
    jp (hl)
ec_axis:
    or a
    sbc hl,de
    bit 7,h
    jr nz,ec_before
    ld a,h
    or a
    jr nz,ec_outside
    ld a,l
    cp #160
    jr nc,ec_outside
    ld a,#160
    sub l
    cp b
    jr nc,ec_whole
    ld b,a
ec_whole:
    add hl,de
    ld c,#0
    jr ec_finish
ec_before:
    ld a,h
    cp #255
    jr nz,ec_outside
    xor a
    sub l
    cp b
    jr nc,ec_outside
    ld c,a
    ld a,b
    sub c
    ld b,a
    ex de,hl
ec_finish:
    ld e,b
    ld d,#0
    push hl
    add hl,de
    ex de,hl
    pop hl
    or a
    ret
ec_outside:
    scf
    ret
_en2_blit_full::
    ld a,(_g_moving_span)
    cp #8
    jp nz,_moving_blit_box
    ld hl,(_g_moving_sprite)
    ld de,(_g_moving_dst)
    ld bc,(_g_moving_background)
    ld a,(_g_moving_rows)
    or a
    ret z
    push ix
    .db 0xdd,0x67
ec_row:
    push de
    ld a,e
    cp #249
    jr nc,ec_cross
    .rept 7
    ld a,(de)
    ld (bc),a
    inc c
    and (hl)
    inc l
    or (hl)
    inc l
    ld (de),a
    inc e
    .endm
    ld a,(de)
    ld (bc),a
    inc c
    and (hl)
    inc l
    or (hl)
    inc hl
    ld (de),a
ec_advance:
    pop de
    ld a,d
    add a,#8
    ld d,a
    and #0x38
    jr nz,ec_cont
    ld a,d
    sub #0x40
    ld d,a
    ld a,e
    add a,#80
    ld e,a
    jr nc,ec_cont
    ld a,d
    inc a
    and #0xc7
    ld d,a
ec_cont:
    .db 0xdd,0x25
    jp nz,ec_row
    pop ix
    ret
ec_cross:
    .db 0xdd,0x2e,8
ec_loop:
    ld a,(de)
    ld (bc),a
    inc c
    and (hl)
    inc l
    or (hl)
    inc hl
    ld (de),a
    inc de
    ld a,d
    and #7
    or e
    jr nz,ec_safe
    ld a,d
    sub #8
    ld d,a
ec_safe:
    .db 0xdd,0x2d
    jr nz,ec_loop
    jr ec_advance

;; Exact cache hits return a cell pointer in DE. Misses reuse the C loader.
_en2_cell::
    cp #16
    jr c,cache_valid
    xor a
cache_valid:
    ld c,a
    ld a,l
    or a
    jr z,cache_key
    set 7,c
cache_key:
    ld hl,#_s_cache_who
    ld b,#255
    ld e,#0
cache_scan:
    ld a,(hl)
    xor c
    jr z,cache_found
    cp #128
    jr nz,cache_skip
    ld b,e
cache_skip:
    inc l
    inc e
    ld a,e
    cp #6
    jr c,cache_scan
    ld a,c
    ld l,b
    jp _en2_cell_miss
cache_found:
    ld a,e
    add a,a
    add a,#0x4c
    ld d,a
    ld e,#0
    ret

    .globl _g_en_y, _g_en_dx, _g_en_nx

;; ============================================================
;; void en2_op1(Enemy* e, u16 max_vx)   [sdcccall(1): HL=e, DE=max_vx]
;; 1:1 DOS object_func_op1 (objects.c:16-41) + inèrcia (level.c:1724-1757).
;;   e->shoot_timer (+9): (i8)vx (-max_vx..+max_vx, pas +-4/frame)
;;   e->on_ground   (+7): bit 1 = special_anim==2 (escut/atac)
;;   Actualitza g_en_dx i g_en_nx. Preserva IX.
;; ============================================================
_en2_op1::
    push    ix
    push    hl
    pop     ix                  ;; IX = Enemy* e
    ld      b, e                ;; B = max_vx (20 o 24)

    res     1, 7(ix)            ;; e->on_ground &= 1

    ;; dx = g_en_jake_x - e->x
    ld      hl, (_g_en_jake_x)
    ld      e, 0(ix)
    ld      d, 1(ix)
    or      a
    sbc     hl, de              ;; HL = dx (signed 16-bit)
    ld      c, h                ;; C bit 7 = signe de dx

    ;; (u16)(dx + 12) < 25
    ld      de, #12
    add     hl, de
    ld      a, h
    or      a
    jr      nz, op1_vel$
    ld      a, l
    cp      #25
    jr      nc, op1_vel$

    ;; dy = g_en_jake_y - g_en_y
    ld      hl, (_g_en_jake_y)
    ld      de, (_g_en_y)
    or      a
    sbc     hl, de              ;; HL = dy (signed 16-bit)

    ;; dy <= 10  <=>  (10 - dy) >= 0
    ex      de, hl              ;; DE = dy
    ld      hl, #10
    or      a
    sbc     hl, de
    bit     7, h
    jr      nz, op1_vel$

    ;; dy > -20  <=>  (dy + 19) >= 0
    ld      hl, #19
    add     hl, de
    bit     7, h
    jr      nz, op1_chk50$
    set     1, 7(ix)            ;; special_anim = 2, tvx = 0
    jr      op1_vel$

op1_chk50$:
    ;; dy < -50  <=>  (dy + 50) < 0
    ld      hl, #50
    add     hl, de
    bit     7, h
    jr      z, op1_vel$

    ;; gira cap a en Jake (dx < 0 -> -1, dx >= 0 -> +1)
    ld      a, #1
    bit     7, c
    jr      z, op1_setdir$
    ld      a, #0xFF
op1_setdir$:
    ld      4(ix), a            ;; e->dir

op1_vel$:
    ;; tvx = (e->on_ground & 2) ? 0 : ((e->dir > 0) ? max_vx : -max_vx)
    xor     a
    bit     1, 7(ix)
    jr      nz, op1_have_tvx$
    ld      a, b
    bit     7, 4(ix)
    jr      z, op1_have_tvx$
    neg
op1_have_tvx$:
    ld      c, a                ;; C = tvx (-24..+24)
    ld      a, 9(ix)            ;; A = vx  (-24..+24)
    sub     c                   ;; |vx - tvx| <= 48, sense overflow
    jr      z, op1_vx_done$
    ld      a, 9(ix)            ;; LD no altera flags!
    jp      m, op1_vx_inc$
    sub     #4
    jr      op1_vx_store$
op1_vx_inc$:
    add     a, #4
op1_vx_store$:
    ld      9(ix), a
op1_vx_done$:
    ld      a, 9(ix)
    sra     a
    sra     a
    sra     a                   ;; vx >> 3
    ld      l, a
    rlca
    sbc     a, a
    ld      h, a                ;; HL = (i16)(vx >> 3) = g_en_dx
    ld      (_g_en_dx), hl
    ld      e, 0(ix)
    ld      d, 1(ix)
    add     hl, de              ;; HL = e->x + g_en_dx = g_en_nx
    ld      (_g_en_nx), hl
    pop     ix
    ret

    .globl _s_enemies, _s_cache_who, _s_cache_next, _g_enemy_decomp_cnt, _s_bg_owner

;; ============================================================
;; void en2_init(void)   [Z80 ASM, replaces ~250 B C -> ~65 B]
;; ============================================================
_en2_init::
    ld      hl, #_s_cache_who
    ld      b, #6
    ld      a, #0xFF
1$:
    ld      (hl), a
    inc     hl
    djnz    1$
    xor     a
    ld      (_s_cache_next), a
    ld      (_g_enemy_decomp_cnt), a
    ld      (_s_proj + 13), a   ;; s_proj.cooldown = 0

    ld      hl, #0x4B14         ;; s_spawn (26 x 9B)
    ld      de, #_s_enemies     ;; s_enemies (26 x 13B)
    ld      a, #26
2$:
    push    af
    ld      bc, #4
    ldir                        ;; x(2B)+y8(2B); HL=&sp->kind, DE=&e->dir
    ld      c, (hl)             ;; C = sp->kind
    inc     hl
    ld      a, (hl)             ;; A = sp->vx
    or      a
    ld      a, #1
    jr      nz, 3$
    ld      a, #0xFF
3$:
    ld      (de), a             ;; e->dir
    inc     de
    xor     a
    ld      (de), a             ;; e->vy lo = 0
    inc     de
    ld      (de), a             ;; e->vy hi = 0
    inc     de
    ld      a, c                ;; sp->kind
    cp      #8
    jr      z, 4$
    cp      #19
    ld      a, #0
    jr      nz, 5$
4$:
    ld      a, #1
5$:
    ld      (de), a             ;; e->on_ground = (kind==8 || kind==19) ? 1 : 0
    inc     de
    xor     a
    ld      (de), a             ;; e->tick = 0
    inc     de
    ld      (de), a             ;; e->shoot_timer = 0
    inc     de
    ld      (de), a             ;; e->dead = 0
    inc     de
    inc     de                  ;; skip slot[0]
    inc     de                  ;; skip slot[1] -> DE at next Enemy (+13)
    ld      bc, #4
    add     hl, bc              ;; HL at next Spawn (+9)
    pop     af
    dec     a
    jr      nz, 2$
    ;; fall through into _en2_room_exit

;; ============================================================
;; void en2_room_exit(void)   [Z80 ASM, replaces 71 B C -> ~33 B]
;; ============================================================
_en2_room_exit::
    ld      hl, #_s_bg_owner
    ld      b, #6
    ld      a, #0xFF
1$:
    ld      (hl), a
    inc     hl
    djnz    1$

    ld      hl, #_s_enemies + 11
    ld      de, #12
    ld      b, #26
2$:
    ld      (hl), a             ;; e->slot[0] = -1
    inc     hl
    ld      (hl), a             ;; e->slot[1] = -1
    add     hl, de              ;; +1 +12 = +13 -> next e->slot[0]
    djnz    2$

    xor     a
    ld      (_s_proj + 17), a   ;; drawn_row_count[0] = 0
    ld      (_s_proj + 18), a   ;; drawn_row_count[1] = 0
    ld      (_s_proj + 9), a    ;; kind = 0
    ret
