    .module mus
    .globl _mus_init
    .globl _mus_play
    .globl _mus_stop
    .globl _mus_load_c5
    .globl _akg_init
    .globl _akg_play
    .globl _akg_stop
    .globl _bank_set
    .globl _bank_restore
    .globl _g_mus_ready
    .area _CODE

;; ============================================================
;; mus.s - Stubs centrals del player AKG (banc C1, AT3).
;; Pagina C1, crida Init/Play, restaura el banc del caller (central o
;; FRONT banked: nest-safe via bank_set/bank_restore). Salva TOTS els
;; registres (el player optimitzat els trepitja) + DI/EI (el player juga
;; amb SP; la ISR usa la pila: amb EI rebentaria).
;; Crida SEMPRE amb EI (game loop i FRONT ho son).
;; MUS_SONG_SLOT ha de coincidir amb build.py (assert al link).
;; ============================================================

;; mus_init: HL = slot, A = subsongo 0; crida Init.
_mus_init::
    di
    push    af
    push    bc
    push    de
    push    hl
    push    ix
    push    iy
    ld      a, #0xC1
    call    _bank_set             ;; A = prev
    push    af
    ld      a, (0x7C00)
    cp      #'L'
    jr      z, mi_copied$
    ld      hl, #0x5D00
    ld      de, #0x7C00
    ld      bc, #1024
    ldir                          ;; copia LVLCHS (862 B) + sfx_classic (162 B)
mi_copied$:
    ld      hl, #0x5000           ;; MUS_SONG_SLOT (cf. mus.h/build.py)
    xor     a                     ;; subsongo 0
    call    _akg_init
    pop     af
    call    _bank_restore
    pop     iy
    pop     ix
    pop     hl
    pop     de
    pop     bc
    pop     af
    ld      a, #1
    ld      (_g_mus_ready), a     ;; player llest: la ISR ja pot sonar
    ei
    ret

;; mus_play: avanca 1 tick de 50 Hz. ISR-ONLY (nomes la ISR el crida, que
;; ja entra en DI i fa ei/reti; el di/ei aqui re-activaria interrupcions en
;; plena ISR = ISR niuada + player reentrant = crash). Preserva TOT.
_mus_play::
    push    af
    push    bc
    push    de
    push    hl
    push    ix
    push    iy
    ld      a, #0xC1
    call    _bank_set             ;; A = prev
    push    af
    call    _akg_play
    pop     af
    call    _bank_restore
    pop     iy
    pop     ix
    pop     hl
    pop     de
    pop     bc
    pop     af
    ret

;; mus_stop: silencia l'AY (volums 0 + mixer off) SENSE tocar la posicio:
;; la ISR repren on era (HOLD net). Crida'l ABANS de lectures FDC (el HOLD
;; congela el player pero l'AY mantindria l'ultima nota = drone). Segur en
;; player no-iniciat (Stop nomes escriu regs + SaveSP, no llegeix canco).
_mus_stop::
    di
    xor     a
    ld      (_g_mus_ready), a     ;; evita Play sobre canco/player descarregat
    ld      (_g_sfx_req), a       ;; descarta peticio SFX pendent
    push    af
    push    bc
    push    de
    push    hl
    push    ix
    push    iy
    ld      a, #0xC1
    call    _bank_set             ;; A = prev
    push    af
    ld      a, (0x7C00)
    cp      #'L'
    jr      nz, ms_no_sfx$
    call    0x7F60                ;; sfx_stop a C1:0x7F60
ms_no_sfx$:
    call    _akg_stop
    pop     af
    call    _bank_restore
    pop     iy
    pop     ix
    pop     hl
    pop     de
    pop     bc
    pop     af
    ei
    ret

;; mus_load_c5: copia 0x0C80 (3200 B >= song_intro 3091 B) de C5:0x7000
;; a C1:0x5000 via buffer de 64 B a la pila i reinicia AKG.
;; Preserva IX/IY i el banc del caller (segur des de C5 o resident).
_mus_load_c5::
    call    _mus_stop             ;; silencia AY i _g_mus_ready = 0
    di
    ld      a, #0xC5
    call    _bank_set             ;; A = banc anterior
    push    af
    ld      hl, #-64
    add     hl, sp
    ld      sp, hl                ;; buf[64] a SP+0..SP+63
    ld      hl, #0x7000           ;; src (C5)
    ld      de, #0x5000           ;; dst (C1)
    ld      a, #50                ;; 50 * 64 = 3200 B (0x0C80)
mlc_loop$:
    push    af                    ;; [SP+0]=cnt, buf=SP+2
    push    de                    ;; [SP+0]=dst, [SP+2]=cnt, buf=SP+4
    ld      de, #4
    ex      de, hl                ;; DE=src, HL=4
    add     hl, sp                ;; HL=&buf[0]
    ex      de, hl                ;; HL=src, DE=&buf[0]
    ld      bc, #64
    ldir                          ;; C5:src -> buf; HL=src+64, BC=0
    pop     de                    ;; DE=dst; [SP+0]=cnt, buf=SP+2
    push    hl                    ;; [SP+0]=src+64, [SP+2]=cnt, buf=SP+4
    ld      b, #0x7F              ;; C ja es 0 despres de ldir -> port 0x7F00
    ld      a, #0xC1
    out     (c), a                ;; mapeja C1 (DI actiu)
    ld      hl, #4
    add     hl, sp                ;; HL=&buf[0]
    ld      bc, #64
    ldir                          ;; buf -> C1:dst; DE=dst+64, BC=0
    ld      b, #0x7F
    ld      a, #0xC5
    out     (c), a                ;; torna a C5
    pop     hl                    ;; HL=src+64
    pop     af                    ;; A=cnt; buf=SP+0
    dec     a
    jr      nz, mlc_loop$
    ld      hl, #64
    add     hl, sp
    ld      sp, hl
    pop     af                    ;; prev_bank
    call    _bank_restore         ;; restaura _g_bank i port 0x7F00
    jp      _mus_init             ;; init song_intro @ C1:0x5000, _g_mus_ready=1, EI

;; Taula compacta d'11 SFX DOS 1:1 (llegida per C1:0x7F5E dins mus_play)
_g_sfx_tbl::
    .db sfx0$ - sfx_base$, sfx1$ - sfx_base$, sfx2$ - sfx_base$, sfx3$ - sfx_base$
    .db sfx4$ - sfx_base$, sfx5$ - sfx_base$, sfx6$ - sfx_base$, sfx7$ - sfx_base$
    .db sfx8$ - sfx_base$, sfx9$ - sfx_base$, sfx10$ - sfx_base$
sfx_base$:
sfx0$: .db 0, 0xF5, 120, 0xF0, 0                              ;; SFX_JUMP
sfx1$: .db 0, 0xF5, 155, 0xF0, 0xC4, 80, 0xF6, 0              ;; SFX_SPRING
sfx2$: .db 18, 0xF4, 110, 28, 0                               ;; SFX_BONK
sfx3$: .db 0, 0xF1, 71, 0, 0xF2, 47, 0, 0xA1, 37, 0, 0        ;; SFX_GRAB
sfx4$: .db 8, 0xF5, 42, 18, 0                                 ;; SFX_THROW
sfx5$: .db 0, 0xF2, 31, 0, 0xF4, 23, 0, 0x92, 23, 0, 0        ;; SFX_VINYL
sfx6$: .db 0, 0xF2, 95, 0, 0xF2, 112, 0, 0xE2, 134, 0, 0xA2, 159, 0, 0 ;; SFX_BAD
sfx7$: .db 24, 0xF5, 150, 16, 0xA4, 220, 6, 0                 ;; SFX_HURT
sfx8$: .db 0, 0xF3, 60, 0, 0xF3, 47, 0, 0xF3, 40, 0, 0xF4, 30, 0, 0 ;; SFX_POWERUP
sfx9$: .db 0, 0xF3, 60, 0, 0xF3, 47, 0, 0xF3, 40, 0, 0xF5, 30, 0, 0xF3, 40, 0, 0xF5, 30, 0, 0 ;; SFX_COMPLETE
sfx10$: .db 0, 0xF2, 90, 0, 0xC2, 140, 0, 0xE2, 65, 0, 0      ;; SFX_DOOR

    .area _DATA
_g_sfx_req::
    .db 0
