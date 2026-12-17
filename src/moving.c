// ============================================================
// moving.c - Part RESIDENT del mòdul d'objectes mòbils (CP-2.2)
// ------------------------------------------------------------
// La lògica (init/update/conveyor/push/find + efectes de tiles
// i física de nivell) viu al Banc 5 (src/moving_bank.c, 0x6E00)
// i s'hi crida via call_banked() amb el bloc de paràmetres bc_*.
// Els ascensors (draw/restore) viuen al Banc 1 (src/level_code.c, 0x6934).
// ============================================================
#include "cpctelera.h"
#include "bank.h"
#include "moving.h"
#include "sprite.h"
#include "fdc.h"
#include "level_params.h"
#ifdef PLUS_BUILD
#include "plus_asic.h"
u8 g_rom_tiles_slot = ROM_SLOT_TILES_BASE;
u8 g_rom_enemi_slot = ROM_SLOT_ENEMI_BASE;
u8 g_rom_bank5_slot = ROM_SLOT_BANK5_BASE;
#endif


// Slots fixos de la taula de salts del Banc 5: a moving.h (font unica).

MovingElevator g_mag_elevators[MAG_MOVER_COUNT];

// Bloc de paràmetres resident per crides bankades (CP-2.2).
u16 bc_a, bc_b, bc_c, bc_d, bc_e;
i16 bc_r;
i16 g_belt_push;
u8  g_on_ice;

i16 g_en_view_x, g_en_view_y;
i16 g_en_jake_x, g_en_jake_y;
i16 g_en_act_xmin, g_en_act_ymin8;
i16 g_en_y, g_en_nx, g_en_dx;
i16 g_en_dy, g_en_dx_jake;
i16 g_en_clip_x0, g_en_clip_x1, g_en_clip_y0, g_en_clip_y1;
u8  g_en_start_byte, g_en_byte_count, g_en_start_row, g_en_row_count;

u8 s_conveyor_phase;
u8 s_conveyor_tick;
u8 s_page_conveyor_phase[2];
// Posicio de cada sequencia animada (0..len-1). S'avanca 1 cop per tick i
// per sequencia, en lloc de fer 'st mod len' per cada span (54 a L2).
u8 s_anim_pos[24];

void moving_init(void) {
#ifdef PLUS_BUILD
    call_banked(g_rom_bank5_slot, BC_INIT);
#else
    call_banked(0xC5, BC_INIT);
#endif
}

u8 g_vinyls_count;
u8 g_hearts_count;
u8 g_lives_count;
u8 g_has_instrument;
u8 g_level_complete;
u8 g_checkpoint;
u8 g_enemy_decomp_cnt;
u8 s_dance_timer;
u8 g_popup_timer;
u8 g_popup_drawn[2];

void moving_update(void) {
#ifdef PLUS_BUILD
    call_banked(g_rom_bank5_slot, BC_UPDATE);
#else
    call_banked(0xC5, BC_UPDATE);
#endif
}

// anim_tick_c5() viu en ASM natiu a engine/tile_blit.s (0 B d'IX frame).

// 1:1 DOS init_level(): reinicia el MON (plataformes, fases, instrument)
// sense tocar els comptadors. Es crida al reinici per mort.
void moving_respawn(void) {
#ifdef PLUS_BUILD
    call_banked(g_rom_bank5_slot, BC_RESPAWN);
#else
    call_banked(0xC5, BC_RESPAWN);
#endif
}

void moving_popup_restore(u8 page) {
    bc_a = page;
#ifdef PLUS_BUILD
    call_banked(g_rom_bank5_slot, BC_RESTORE);
#else
    call_banked(0xC5, BC_RESTORE);
#endif
}

// Slots del codi del nivell al Banc 1 / slot ENEMI: la BASE ve del paquet
// (s_lv.code_exc_off); engine/bank1_table.s hi posa draw a +0, restore a +3 i conveyor a +6.
#ifdef PLUS_BUILD
#define LC1_DRAW     ((void*)0xF100u)
#define LC1_RESTORE  ((void*)0xF103u)
#define LC1_CONVEYOR ((void*)0xF106u)
#else
#define LC1_DRAW     ((void*)(u16)(s_lv.code_exc_off))
#define LC1_RESTORE  ((void*)(u16)(s_lv.code_exc_off + 3))
#define LC1_CONVEYOR ((void*)(u16)(s_lv.code_exc_off + 6))
#endif

void moving_restore(u8 page, u8 force) {
    (void)force;
    if (!s_lv.code_exc_off) return;   // nivell sense codi d'excepcions
    bc_a = page;
#ifdef PLUS_BUILD
    call_banked(g_rom_enemi_slot, LC1_RESTORE);
#else
    call_banked(0xC0, LC1_RESTORE);
#endif
}

void moving_draw(u8 page, u16 cam_x4, u16 cam_row) {
    if (!s_lv.code_exc_off) return;   // nivell sense ascensors
    bc_a = page;
    bc_b = cam_x4;
    bc_c = cam_row;
#ifdef PLUS_BUILD
    call_banked(g_rom_enemi_slot, LC1_DRAW);
#else
    call_banked(0xC0, LC1_DRAW);
#endif
}

void moving_draw_conveyor_tiles(void) {
#ifdef PLUS_BUILD
    call_banked(g_rom_bank5_slot, BC_CONVEYOR);
#else
    call_banked(0xC5, BC_CONVEYOR);
#endif
}

i16 moving_conveyor_push(void) {
#ifdef PLUS_BUILD
    call_banked(g_rom_bank5_slot, BC_PUSH);
#else
    call_banked(0xC5, BC_PUSH);
#endif
    return bc_r;
}

i8 moving_find_landing(void) {
#ifdef PLUS_BUILD
    call_banked(g_rom_bank5_slot, BC_FIND);
#else
    call_banked(0xC5, BC_FIND);
#endif
    return (i8)bc_r;
}

// Trampolins al modul C6 / slot ENEMI ROM (0xC000 en Plus, 0x5A00 en classic)
#ifdef PLUS_BUILD
#define EN_BANK      g_rom_enemi_slot
#define EN_SLOT(n)   ((void*)(0xC000u + (n) * 3))
#else
#define EN_BANK      0xC6
#define EN_SLOT(n)   ((void*)(0x5A00 + (n) * 3))
#endif
void enemy_init(void) { call_banked(EN_BANK, EN_SLOT(3)); }
void enemy_update(void) { call_banked(EN_BANK, EN_SLOT(0)); }
void enemy_restore(u8 page) { bc_a = page; call_banked(EN_BANK, EN_SLOT(1)); }
void enemy_draw(u8 page) {
    bc_a = page;
    call_banked(EN_BANK, EN_SLOT(2));
}

u8 enemy_check_player_hit(i16 px, i16 py, u8 crouch) {
    bc_a = (u16)px;
    bc_b = (u16)py;
    bc_c = (u16)crouch;
    call_banked(EN_BANK, EN_SLOT(4));
    return (u8)bc_r;
}

// M1: clau del dirty-flag del sprite_restore_player (tot en ASM al pak
// C6, slot 7: el cost en C al bucle de main() era +223 B d'allocator).
// mode 0 (check) -> escriu s_spr_clean; mode 1 (save) -> desa la clau.
void enemy_spr_key(u8 mode) { bc_a = mode; call_banked(EN_BANK, EN_SLOT(7)); }

u8 enemy_check_crate_hit(i16 cx, i16 cy, i16 cvx) {
    bc_a = (u16)cx;
    bc_b = (u16)cy;
    bc_c = (u16)cvx;
    call_banked(EN_BANK, EN_SLOT(5));
    return (u8)bc_r;
}

// enemy_room_exit i fdc_crc16 viuen en ASM natiu a engine/tile_blit.s.

#ifndef PLUS_BUILD
// --- Carregador FDC banquet (F1) ---
#define FDC_BANK_BASE 0x8000
#define FDC_BANK_ENTRY ((u8(*)(u8, const DiskFileDesc*, u8, void*))FDC_BANK_BASE)
extern const u16 g_crc_fdc;
extern const u16 g_len_fdc; // = FDC.BIN sencer (main.c; el build ho verifica)
static u8 s_fdc_ready = 0;

void fdc_motor_off(void) {
    __asm
        ld      bc, #0xFA7E
        xor     a
        out     (c), a
    __endasm;
    *(volatile u8*)0xBE0B = 0;
    *(volatile u8*)0xBE0C = 0;
    *(volatile u8*)0xBE0D = 0xFF;
    *(volatile u8*)0xBE0E = 0;
}
u8 fdc_load_file(u8 home_bank, const DiskFileDesc* d, u8 bk, void* ad) {
    volatile const DiskFileDesc* file_d = d;
    if (!s_fdc_ready) {
        u8 prev = bank_get();
        u8 i;
        for (i = 0; i < 2; i++) {
            u16 off = (u16)(i << 9);
            bank_set(0xC6);
            cpct_memcpy((void*)0xBC00, (const void*)(0x7000 + off), 512);
            bank_set(0xC0);
            cpct_memcpy((void*)(0x7800 + off), (const void*)0xBC00, 512);
        }
        bank_restore(prev);
        s_fdc_ready = 1;
    }
    if (!file_d) return 1;

    // VRAM Page 1 (0x8000..0xBFFF) is overwritten during gameplay.
    // Always restore the resident FDC driver to 0x8000 from master copy at C0:0x7800.
    __asm
        push    de
        ld      a, #0xC0
        call    _bank_set
        push    af
        ld      bc, (_g_len_fdc)
        ld      de, #0x8000
        ld      hl, #0x7800
        ld      a, b
        or      c
        jr      z, 00138$
        ldir
00138$:
        pop     af
        call    _bank_restore
        pop     de
    __endasm;

    *(volatile u8*)0xBE0A |= 0x80;
    return FDC_BANK_ENTRY(home_bank, (const DiskFileDesc*)file_d, bk, ad);
}
#endif


