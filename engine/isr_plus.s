;; ============================================================================
;; isr_plus.s - IM1 ISR per CPC 6128 Plus (300 Hz normal + PRI Split-Screen)
;; Mode normal (_g_plus_hud_split == 0): identica a engine/isr.s (300 Hz + mus_play).
;; Mode Split (_g_plus_hud_split != 0):
;;   - Fase 0 (PRI=160): carrega paleta HUD (32B -> 0x6400), reprograma PRI=178.
;;   - Fase 1 (PRI=178): carrega paleta BG (32B -> 0x6400), reprograma PRI=160,
;;     suma 6 ticks (50 Hz) i crida _mus_play si toca.
;; ============================================================================
        .module isr
        .optsdcc -mz80 sdcccall(1)

        .globl _cpc_install_isr
        .globl _g_ticks
        .globl _g_irq_phase
        .globl _g_mus_hold
        .globl _g_mus_ready
        .globl _g_bank
        .globl _mus_play
        .globl _g_plus_hud_split
        .globl _g_plus_pri_phase
        .globl _g_plus_bg_pal12
        .globl _g_plus_hud_pal12
        .globl _g_plus_sscr
        .globl _asic_copy_active

PRI_HUD_LINE = 158
PRI_BG_LINE  = 178

        .area _DATA

_g_ticks::          .db 0
_g_irq_phase::      .db 0
_g_mus_hold::       .db 0
_g_plus_hud_split:: .db 0
_g_plus_pri_phase:: .db 0

        .area _CODE

_cpc_install_isr::
        di
        xor     a
        ld      (_asic_copy_active), a
        ld      (_g_ticks), a
        ld      (_g_irq_phase), a
        ld      (_g_plus_hud_split), a
        ld      (_g_plus_pri_phase), a
        ld      hl, #isr_stub
        ld      a, #0xC3
        ld      (0x0038), a
        ld      (0x0039), hl
        im      1
        ei
        ret

isr_stub:
        push    af
        push    hl
        push    bc

        ld      a, (_g_plus_hud_split)
        or      a
        jr      nz, isr_split

        ;; --- Mode classic 300 Hz (Splash / Select / Map / Pause) ---
        ld      hl, #_g_ticks
        inc     (hl)

        ld      bc, #0xF500
        in      a, (c)
        rrca
        ld      hl, #_g_irq_phase
        jr      nc, isr_phase_inc
        ld      (hl), #0
        jr      isr_phase_done
isr_phase_inc:
        inc     (hl)
isr_phase_done:
        ld      a, (_g_mus_hold)
        or      a
        jr      nz, isr_done
        ld      a, (_g_mus_ready)
        or      a
        jr      z, isr_done
        ld      a, (_g_irq_phase)
        cp      #2
        call    z, _mus_play

isr_done:
        ;; Both split paths unmap the ASIC before returning (and before music).
        ;; Resume an interrupted ROM-to-ASIC transfer with the same mapping.
        ld      a, (_asic_copy_active)
        or      a
        jr      z, isr_pop
        ld      bc, #0x7FB8
        out     (c), c
isr_pop:
        pop     bc
        pop     hl
        pop     af
        ei
        reti

isr_split:
        push    de
        ld      a, (_g_plus_pri_phase)
        or      a
        jr      nz, isr_split_bg

        ;; --- Fase 0 (scanline 158): SSCR=0 + pen11=0 + paleta HUD (32x LDI) + PRI=178 ---
        ld      a, #1
        ld      (_g_plus_pri_phase), a
        ld      bc, #0x7FB8
        out     (c), c
        xor     a
        ld      (0x6804), a
        ld      (0x6416), a
        ld      (0x6417), a
        ld      hl, #_g_plus_hud_pal12
        ld      de, #0x6400
        .rept 32
        ldi
        .endm
        ld      a, #PRI_BG_LINE
        ld      (0x6800), a
        ld      bc, #0x7FA0
        out     (c), c
        pop     de
        jp      isr_done

isr_split_bg:
        ;; --- Fase 1 (scanline 178): restaura SSCR + paleta BG + PRI=158 + ticks/mus ---
        xor     a
        ld      (_g_plus_pri_phase), a
        ld      bc, #0x7FB8
        out     (c), c
        ld      a, (_g_plus_sscr)
        ld      (0x6804), a
        ld      hl, #_g_plus_bg_pal12
        ld      de, #0x6400
        ld      bc, #32
        ldir
        ld      a, #PRI_HUD_LINE
        ld      (0x6800), a
        ld      bc, #0x7FA0
        out     (c), c

        ;; 50 Hz = 6 ticks de 300 Hz per frame
        ld      hl, #_g_ticks
        ld      a, (hl)
        add     a, #6
        ld      (hl), a

        ld      a, (_g_mus_hold)
        or      a
        jr      nz, isr_split_ret
        ld      a, (_g_mus_ready)
        or      a
        call    nz, _mus_play
isr_split_ret:
        pop     de
        jp      isr_done
