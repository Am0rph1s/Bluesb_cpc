;; ============================================================================
;; plus_boot.s -- CPC Plus / GX4000 cartridge cold entry at 0x0000 (bank cb00)
;; On CPC Plus reset, bank 0 is mapped to Lower ROM (0x0000..0x3FFF).
;; Copies plus_tramp.bin from 0x0100 to RAM 0xB000 and jumps there, never
;; touching 0x7F8C while executing inside Lower ROM.
;; ============================================================================
        .module plus_boot

        .globl PLUS_TRAMP_LEN

        .area _CODE

_plus_boot_start::
        di
        im 1
        ld sp, #0xBFF0
        ld hl, #0x0100
        ld de, #0xB000
        ld bc, #PLUS_TRAMP_LEN
        ldir
        jp 0xB000

        .area _DATA
