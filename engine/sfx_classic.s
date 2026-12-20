        .module sfx_classic
        .globl _g_sfx_req
        .globl _g_sfx_tbl
        .globl AKG_REG45
        .globl AKG_REG6
        .globl AKG_REG8
        .globl AKG_REG9
        .globl AKG_REG10
        .area _CODE

;; 0x7F5E: cridat des de PlayerAkg abans d'enviar registres (IN: A = R7, OUT: A = R7)
        jr      sfx_tick
;; 0x7F60: cridat des de _mus_stop
sfx_stop::
        xor     a
        ld      (sfx_cnt), a
        ret

sfx_tick:
        ld      c, a                    ;; desa R7
        ld      a, (_g_sfx_req)
        or      a
        jr      z, sfx_cont
        ld      d, #0
        dec     a
        ld      e, a
        xor     a
        ld      (_g_sfx_req), a
        ld      hl, #_g_sfx_tbl
        add     hl, de
        ld      e, (hl)
        ld      hl, #_g_sfx_tbl + 11
        add     hl, de
        ld      a, (hl)                 ;; noise_cfg
        ld      (sfx_noise), a
        inc     hl
        jr      sfx_load_seg

sfx_cont:
        ld      hl, #sfx_cnt
        ld      a, (hl)
        or      a
        jr      z, sfx_done
        dec     (hl)
        jr      z, sfx_next_seg
        inc     hl                      ;; sfx_vol
        inc     hl                      ;; sfx_per
        ld      a, (hl)
        inc     hl                      ;; sfx_dper
        add     a, (hl)
        dec     hl                      ;; sfx_per
        ld      (hl), a
        jr      sfx_emit

sfx_next_seg:
        ld      hl, (sfx_ptr)
sfx_load_seg:
        ld      a, (hl)                 ;; b0 = (vol<<4)|frames, o 0 = fi
        or      a
        jr      z, sfx_done
        ld      b, a
        and     #0x0F
        ld      (sfx_cnt), a
        ld      a, b
        rrca
        rrca
        rrca
        rrca
        and     #0x0F
        ld      (sfx_vol), a
        inc     hl
        ld      a, (hl)
        ld      (sfx_per), a
        inc     hl
        ld      a, (hl)
        ld      (sfx_dper), a
        inc     hl
        ld      (sfx_ptr), hl

sfx_emit:
        ld      a, (sfx_per)
        ld      l, a
        ld      h, #0
        add     hl, hl
        ld      (AKG_REG45), hl
        ld      a, (sfx_vol)
        ld      (AKG_REG10), a
        ld      hl, #AKG_REG8
        call    sfx_duck
        ld      hl, #AKG_REG9
        call    sfx_duck
        ld      a, c
        and     #0xDB                   ;; canal C to + soroll actius
        ld      b, a
        ld      a, (sfx_noise)
        or      a
        jr      z, sfx_nn
        ld      (AKG_REG6), a
        jr      sfx_retb
sfx_nn:
        set     5, b                    ;; canal C nomes to
sfx_retb:
        ld      a, b
        ret

sfx_done:
        ld      a, c
        ret

sfx_duck:
        ld      a, (hl)
        bit     4, a
        ret     nz
        sub     #3
        jr      nc, sfx_dk_ok
        xor     a
sfx_dk_ok:
        ld      (hl), a
        ret

sfx_cnt:   .db 0
sfx_vol:   .db 0
sfx_per:   .db 0
sfx_dper:  .db 0
sfx_noise: .db 0
sfx_ptr:   .dw 0
        .area _DATA
