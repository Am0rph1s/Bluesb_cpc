;; ============================================================================
;; video_plus.s - Inicialitzacio de video Mode 0 + delegacio paleta 12-bit ASIC
;; Manté exactament el mateix ABI que engine/video.s.
;; ============================================================================
        .module video
        .optsdcc -mz80 sdcccall(1)

        .globl _video_init
        .globl _crtc_set_display_start
        .globl _palette_black
        .globl _palette_restore
        .globl _palette_table
        .globl _plus_palette_black
        .globl _plus_palette_restore

        .area _CODE

_video_init::
        call    _plus_palette_black
        di
        ld      bc, #0x7F84
        out     (c), c

        ld      hl, #crtc_table
        ld      c, #0x00
1$:
        ld      b, #0xBC
        out     (c), c
        ld      a, (hl)
        inc     hl
        ld      b, #0xBD
        out     (c), a
        inc     c
        ld      a, c
        cp      #0x0E
        jr      nz, 1$

        ei
        ret

_palette_black::
        jp      _plus_palette_black

_palette_restore::
        jp      _plus_palette_restore

_crtc_set_display_start::
        ld      bc, #0xBC0D
        out     (c), c
        ld      a, l
        ld      b, #0xBD
        out     (c), a
        ld      bc, #0xBC0C
        out     (c), c
        ld      a, h
        ld      b, #0xBD
        out     (c), a
        ret

crtc_table:
        .db  0x3F, 0x28, 0x2E, 0x8E, 0x26, 0x00, 0x16, 0x1F
        .db  0x00, 0x07, 0x00, 0x00, 0x20, 0x00

_palette_table::
        .ds 16
