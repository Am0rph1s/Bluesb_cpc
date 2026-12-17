;; ============================================================================
;; cpc_hardware_plus.s - Maquinari CPC 64K ROM-first (GX4000 / 464+ / 6128+)
;; Substitueix engine/cpc_hardware.s a PLUS_BUILD sense tocar el joc classic.
;; En lloc de 0x7FCx (128K RAM banking), _bank_set/_call_banked seleccionen
;; el slot de cartutx ROM (0..31) via port 0xDF00 (0x80|slot) amb Upper ROM ON.
;; ============================================================================

    .module cpc_hardware
    .optsdcc -mz80 sdcccall(1)

    .globl _cpct_disableFirmware
    .globl _cpct_setVideoMode
    .globl _cpct_setBorder
    .globl _cpct_setPALColour
    .globl _cpct_waitVSYNC
    .globl _cpct_scanKeyboard_f
    .globl _cpct_isKeyPressed
    .globl _cpc_bank_set
    .globl _cpc_bank_restore
    .globl _bank_set
    .globl _bank_restore
    .globl _bank_get
    .globl _call_banked
    .globl _plus_rom_zx0
    .globl _zx0_decompress
    .globl _g_bank

    .globl _cpct_keyboardStatusBuffer
    .globl _cpct_mode_rom_status

    .area _CODE

;; ============================================================
;; bank_set(u8 slot) / cpc_bank_set(u8 slot)
;; __sdcccall(1): A = slot ROM (0..31). Retorna slot anterior en A.
;; ============================================================
_bank_set::
_cpc_bank_set::
    ld      hl, #_g_bank
    ld      e, (hl)             ;; E = slot anterior
    ld      (hl), a             ;; _g_bank = nou slot (PRIMER abans de l'OUT!)
    or      #0x80
    ld      bc, #0xDF00
    out     (c), a              ;; Selecciona slot Upper ROM del cartutx
    ld      a, e                ;; Retorna slot anterior
    ret

;; ============================================================
;; bank_restore(u8 prev_slot)
;; __sdcccall(1): A = prev_slot
;; ============================================================
_bank_restore::
    ld      hl, #_g_bank
    ld      (hl), a
    or      #0x80
    ld      bc, #0xDF00
    out     (c), a
    ret

_cpc_bank_restore::
    ret

_bank_get::
    ld      a, (_g_bank)
    ret

;; ============================================================
;; call_banked(u8 slot, void* fn_ptr)
;; __sdcccall(1): A = slot (0..31), DE = fn_ptr (0xC000..0xFFFF)
;; Commuta Upper ROM a 'slot', crida 'fn_ptr', restaura el slot previ
;; i preserva AF i HL de retorn.
;; ============================================================
_call_banked::
    ld      hl, #_g_bank
    ld      c, (hl)             ;; C = slot anterior
    push    bc                  ;; desa slot anterior a la pila
    ld      (hl), a
    or      #0x80
    ld      bc, #0xDF00
    out     (c), a

    ld      hl, #banked_ret$
    push    hl                  ;; adreça de retorn
    push    de                  ;; fn_ptr
    ret

banked_ret$:
    pop     bc                  ;; C = prev_slot
    push    af
    push    hl
    ld      a, c
    ld      (#_g_bank), a
    or      #0x80
    ld      bc, #0xDF00
    out     (c), a
    pop     hl
    pop     af
    ret

;; ============================================================
;; void plus_rom_zx0(u8 slot, const void* src, void* dst)
;; __sdcccall(1): A = slot, DE = src, (SP+2..3) = dst (2B callee cleanup)
;; ============================================================
_plus_rom_zx0::
    pop     bc                  ;; ret addr
    pop     hl                  ;; dst
    push    bc                  ;; ret addr restaurat
    push    hl                  ;; save dst
    push    de                  ;; save src
    call    _bank_set           ;; A = prev_slot (usa HL, E, BC, A; DE intacte a pila)
    pop     hl                  ;; HL = src
    pop     de                  ;; DE = dst
    push    af                  ;; save prev_slot
    call    _zx0_decompress
    pop     af
    jp      _bank_restore

;; ============================================================
;; cpct_disableFirmware
;; RMR 0x84 = Mode 0 + Lower ROM OFF + Upper ROM ON (cartutx 0xC000)
;; ============================================================
_cpct_disableFirmware::
    di
    ld      bc, #0x7F84
    out     (c), c
    ei
    ret

;; ============================================================
;; cpct_setVideoMode(u8 mode)
;; mode in A (conserva Upper ROM ON: 0x84 | mode)
;; ============================================================
_cpct_setVideoMode::
    and     #0x03
    or      #0x84
    ld      bc, #0x7F00
    out     (c), a
    ret

;; ============================================================
;; cpct_setBorder / cpct_setPALColour / cpct_waitVSYNC / Keyboard
;; ============================================================
_cpct_setBorder::
    push    af
    ld      bc, #0x7F00
    ld      a, #0x10
    out     (c), a
    pop     af
    or      #0x40
    out     (c), a
    ret

_cpct_setPALColour::
    ld      bc, #0x7F00
    out     (c), a
    ld      a, l
    or      #0x40
    out     (c), a
    ret

_cpct_waitVSYNC::
    ld      b, #0xF5
00001$:
    in      a, (c)
    rra
    jr      nc, 00001$
00002$:
    in      a, (c)
    rra
    jr      c, 00002$
    ret

_cpct_scanKeyboard_f::
    di
    ld      bc, #0xF782
    out     (c), c
    ld      bc, #0xF40E
    ld      e, b
    out     (c), c
    ld      bc, #0xF6C0
    ld      d, b
    out     (c), c
    .dw     #0x71ED             ;; out (c), 0
    ld      bc, #0xF792
    out     (c), c

    ld      a, #0x40
    ld      hl, #_cpct_keyboardStatusBuffer

    .rept   9
    ld      b, d
    out     (c), a
    ld      b, e
    ini
    inc     a
    .endm

    ld      b, d
    out     (c), a
    ld      b, e
    ini

    ld      bc, #0xF782
    out     (c), c
    ei
    ret

_cpct_isKeyPressed::
    ld      a, h
    ld      d, a
    ld      h, #0
    ld      bc, #_cpct_keyboardStatusBuffer
    add     hl, bc
    xor     (hl)
    and     d
    ld      l, a
    ret

.area _DATA
_g_bank::                    .db 1
_cpct_keyboardStatusBuffer:: .ds 10
_cpct_mode_rom_status::      .db 0x85
