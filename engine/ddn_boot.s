;; ============================================================================
;; ddn_boot.s -- Dandanator Mini Slot 0 cold entry at 0x0000
;; Dandanator maps Slot 0 at 0x0000..0x3FFF (Zone 0) on reset.
;; Copies ddn_tramp.bin from Flash 0x0100 to RAM 0xB000 and jumps there,
;; so the trampoline can safely disable Zone 0 and populate low RAM.
;; ============================================================================
        .module ddn_boot

        .globl DDN_TRAMP_LEN

        .area _CODE

_ddn_boot_start::
        di
        im 1

        ld sp, #0xBFF0
        ld hl, #0x0100
        ld de, #0xB000
        ld bc, #DDN_TRAMP_LEN
        ldir
        jp 0xB000

        .area _DATA

