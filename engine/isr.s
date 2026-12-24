;; ============================================================
;; isr.s - Vector d'interrupcio minim (IM 1) per al CPC
;; Cal instal.lar-lo ABANS de qualsevol 'ei' (p.ex. el carregador FDC)
;; perque el vector 0x0038 apunti a codi valid en RAM (lower ROM off).
;; ------------------------------------------------------------
;; F1 (portat de la linia master, 19/11): eliminat _mus_div (divisor
;; lliure que derivava del VSYNC) i sincronitzat el tick de musica a
;; _g_irq_phase == 2, lligada al VSYNC via el PPI (0xF5 bit 0).
;; ============================================================
    .module isr
    .optsdcc -mz80 sdcccall(1)

    .globl _cpc_install_isr
    .globl _g_ticks
    .globl _g_mus_hold           ;; _DATA: 1 = motor FDC en lectura (pausa tick)
    .globl _mus_play           ;; stub central (mus.s): ISR-only (ja DI)
    .globl _g_mus_ready        ;; main.c: 1 = player iniciat
    .globl _crtc_set_display_start, _cpct_scanKeyboard_f
    .globl _frame_submit, _frame_wait, _frame_scan_controls, _frame_reset

;; HOLD: ABANS era un absolut 0xBA10 (VRAM pag.2!). El memset(0x8000) del
;; GAME el posava a 0xFF i el render el trepitjava = la ISR no sonava mai
;; mes al joc + AY congelat = drone persistent (vist 13/10/26). Ara viu a
;; _DATA (byte propi): el motor (3 links) hi escriu via EQU generat
;; (obj/fdc_hold.s, patro front_ext) i la ISR el llegeix com a simbol.

    .area _DATA
_g_ticks::
    .db 0
_g_irq_phase::
    .db 0
_g_mus_hold::
    .db 0
frame_pending_ma:
    .dw 0
frame_last_flip:
    .db 0

    .area _CODE

_cpc_install_isr::
    di
    ld      a, #0xC3            ;; JP
    ld      (0x0038), a
    ld      hl, #isr_stub
    ld      (0x0039), hl
    ei
    ret

isr_stub:
    push    af
    push    hl
    push    bc
    ld      hl, #_g_ticks
    inc (hl)
    ;; M0.1/F1 (port de la linia master): sincronitza el tick de musica al
    ;; VSYNC en comptes d'un divisor lliure (_mus_div derivava respecte el
    ;; frame amb les finestres DI de la carrega FDC i sonava a qualsevol
    ;; punt del frame). _g_irq_phase es lligada al VSYNC via el PPI
    ;; (0xF5 bit 0 == 1 -> fase 0; altrament +1): 50 Hz EXACTES en un punt
    ;; deterministic del frame, independent del frame rate del joc.
    ;; Mesurat 19/11 al master: fase==2 a 16/16 mostres, deltas de 6 ticks.
    ld      bc, #0xF500
    in      a, (c)
    rrca
    ld      hl, #_g_irq_phase
    jr      nc, isr_phase_inc
    ld      (hl), #0
    ;; Presenta només al VSYNC i manté el límit de 25 fps.
    ld      hl, (frame_pending_ma)
    ld      a, h
    or      a
    jr      z, isr_done
    ld      hl, #frame_last_flip
    ld      a, (_g_ticks)
    sub     (hl)
    cp      #10
    jr      c, isr_done
    add     a, (hl)
    ld      (hl), a
    ld      hl, (frame_pending_ma)
    call    _crtc_set_display_start
    xor     a
    ld      (frame_pending_ma+1), a
    jr      isr_done
isr_phase_inc:
    inc     (hl)
    ;; Musica: 1 tick player a _g_irq_phase == 2. Salta si HOLD (motor FDC)
    ;; o si el player no esta iniciat (ready=0: C1 buit = reboot segur).
    ;; _mus_play preserva TOT (push propi); nomes cal af/bc/hl del stub.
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
    pop     bc
    pop     hl
    pop     af
    ei
    reti

;; HL és l'adreça CRTC completa. LD (nn),HL publica els dos bytes en
;; una sola instrucció. El byte alt zero indica que la pàgina està lliure.
_frame_submit::
    ld      (frame_pending_ma), hl
    ret

;; Amb interrupcions actives, abans d'escriure a VRAM o canviar de pantalla.
_frame_wait::
    ld      a, (frame_pending_ma+1)
    or      a
    jr      nz, _frame_wait
    ret

;; Si encara no s'ha presentat la pàgina, espera fins a prop del següent
;; VSYNC elegible abans de llegir el comandament.
_frame_scan_controls::
    ld      a, (frame_pending_ma+1)
    or      a
    jp      z, _cpct_scanKeyboard_f
    ld      hl, #frame_last_flip
    ld      a, (_g_ticks)
    sub     (hl)
    cp      #11
    jr      c, _frame_scan_controls
    jp      _cpct_scanKeyboard_f

_frame_reset::
    ld      a, (_g_ticks)
    ld      (frame_last_flip), a
    ret
