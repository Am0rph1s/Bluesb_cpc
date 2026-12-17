;; ============================================================================
;; sprite_plus.s - Minims globals + VSYNC + LUT de reixa per a CPC Plus
;; Substitueix engine/sprite.s + sprite_hflip.s (estalvia ~1.6 KB _CODE i
;; ~670 B _DATA eliminant els buffers SW i el blitter Mode 0 del jugador).
;; ============================================================================
        .module sprite
        .optsdcc -mz80 sdcccall(1)

        .globl _cpc_wait_vsync_start
        .globl _sprite_balloon_init
        .globl _sprite_abort_balloon
        .globl _sprite_restore_balloon
        .globl _sprite_restore_player
        .globl _sprite_grate_box
        .globl _sprite_hflip_init_lut
        .globl _sprite_hflip
        .globl _g_spr_y
        .globl _g_spr_x
        .globl _g_vram_base_hi
        .globl _g_vram_start
        .globl _g_grate_enable
        .globl _g_grate_phase_x
        .globl _g_grate_base_y
        .globl _g_grate_left
        .globl _g_grate_right

        .area _DATA

_g_grate_enable::   .db 0
_g_grate_phase_x::  .db 0
_g_grate_base_y::   .db 0
_g_grate_left::     .db 0
_g_grate_right::    .db 0

_g_spr_y::          .db 0
_g_spr_x::          .db 0
_g_vram_base_hi::   .db 0xC0
_g_vram_start::     .dw 0

        .area _CODE

_cpc_wait_vsync_start::
        ld      b, #0xF5
1$:
        in      a, (c)
        rra
        jr      c, 1$
2$:
        in      a, (c)
        rra
        jr      nc, 2$
        ret

_sprite_balloon_init::
_sprite_abort_balloon::
_sprite_restore_balloon::
_sprite_restore_player::
_sprite_grate_box::
_sprite_hflip_init_lut::
_sprite_hflip::
        ret
