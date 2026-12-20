    .module mus
    .optsdcc -mz80 sdcccall(1)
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
    .globl _g_rom_mus_slot
    .globl _g_rom_song_addr
    .globl _g_rom_song_intro_addr
    .globl _plus_sfx_stop

    .area _DATA
_g_rom_mus_slot::   .db 5
_g_rom_song_addr::  .dw 0xDC00

    .area _CODE

;; ============================================================
;; mus_plus.s - Stubs centrals del player AKG ROM (PLY_AKG_Rom = 1)
;; El player viu en ROM (slots 5/6) amb buffer RAM a 0x7E80.
;; Preserva TOTS els registres i el slot ROM del caller via _bank_set/_bank_restore.
;; ============================================================

_mus_init::
    di
    push    af
    push    bc
    push    de
    push    hl
    push    ix
    push    iy
    ld      a, (_g_rom_mus_slot)
    call    _bank_set
    push    af
    ld      hl, (_g_rom_song_addr)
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
    ld      (_g_mus_ready), a
    ei
    ret

;; ISR-ONLY (s'executa en DI)
_mus_play::
    push    af
    push    bc
    push    de
    push    hl
    push    ix
    push    iy
    ld      a, (_g_rom_mus_slot)
    call    _bank_set
    push    af
    call    _akg_play
    ld      hl, #0x7FF0
    ld      a, (hl)
    or      a
    jr      z, mp_no_sfx$
    dec     (hl)
mp_no_sfx$:
    pop     af
    call    _bank_restore
    pop     iy
    pop     ix
    pop     hl
    pop     de
    pop     bc
    pop     af
    ret

_mus_stop::
    call    _plus_sfx_stop
    di
    xor     a
    ld      (_g_mus_ready), a
    push    af
    push    bc
    push    de
    push    hl
    push    ix
    push    iy
    ld      a, (_g_rom_mus_slot)
    call    _bank_set
    push    af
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

;; L6 fanfare / finals: canvia directament a song_intro en ROM (slot 5) sense copiar!
_mus_load_c5::
    call    _mus_stop
    ld      a, #5
    ld      (_g_rom_mus_slot), a
    ld      hl, #_g_rom_song_intro_addr
    ld      (_g_rom_song_addr), hl
    jp      _mus_init
