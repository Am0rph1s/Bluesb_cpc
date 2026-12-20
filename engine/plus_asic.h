#ifndef PLUS_ASIC_H
#define PLUS_ASIC_H

#include "cpctelera.h"

#define PLUS_SPR_MAG_OFF  0x00
#define PLUS_SPR_MAG_M0   0x0D  // X*4 (16px Mode-0), Y*1 (16 scanlines)
#define PLUS_SPR_X_OFF    0     // Calibrat a CPCSyntaxError (Milestone 5)
#define PLUS_SPR_Y_OFF    0

// Slots fixos de cartutx ROM (.CPR 512 KiB, 64K ROM-first per GX4000 / 464+ / 6128+)
#define ROM_SLOT_FRONT       1
#define ROM_SLOT_FSPLASH     2
#define ROM_SLOT_FMAP        3
#define ROM_SLOT_PLAYERS     4
#define ROM_SLOT_PLAYEREXP_BASE 25
#define ROM_SLOT_MUS0        5
#define ROM_SLOT_MUS1        6
#define ROM_SLOT_TILES_BASE  7
#define ROM_SLOT_ENEMI_BASE  13
#define ROM_SLOT_BANK5_BASE  19
#define ROM_SLOT_SFX         29

#define SFX_JUMP     0
#define SFX_SPRING   1
#define SFX_BONK     2
#define SFX_GRAB     3
#define SFX_THROW    4
#define SFX_VINYL    5
#define SFX_BAD      6
#define SFX_HURT     7
#define SFX_POWERUP  8
#define SFX_COMPLETE 9
#define SFX_DOOR     10

extern u8  g_rom_tiles_slot;
extern u8  g_rom_enemi_slot;
extern u8  g_rom_bank5_slot;
extern u8  g_rom_mus_slot;
extern u16 g_rom_song_addr;
void plus_rom_zx0(u8 slot, const void* src, void* dst);

// Paletes 12-bit ASIC en format cru (RB, 0G): ((R<<4)|B), G
extern u8 g_plus_bg_pal12[32];
extern u8 g_plus_spr_pal12[30];
extern u8 g_plus_hud_pal12[32];

// Estat Split-Screen / PRI a engine/isr.s i SSCR actual a engine/plus_asic.s
extern volatile u8 g_plus_hud_split;
extern volatile u8 g_plus_pri_phase;
extern u8 g_plus_sscr;

// Parametres globals per a plus_spr_apply / plus_spr_upload (resident _DATA)
extern u8  g_plus_spr_slot;
extern u8  g_plus_spr_flip;
extern u8  g_plus_spr_clip;
extern u8  g_plus_spr_grate;
extern i16 g_plus_spr_x;
extern i16 g_plus_spr_y;
extern u8  g_plus_spr_mag;
extern u8  g_plus_spr_expanded;
extern i16 g_plus_bubble_wx;
extern i16 g_plus_bubble_wy;
extern u8  g_plus_bubble_on;

// Helpers residents (segurs des de qualsevol banc via bank_equ.s)
void plus_set_bg_pal(const u8* pal32);
void plus_set_spr_pal(const u8* pal30);
void plus_set_hud_pal(const u8* pal32);
void plus_palette_black(void);
void plus_palette_restore(void);
void plus_set_pen12(u8 pen, u16 rb_g);
void plus_spr_init(void);
void plus_spr_hide_all(void);
void plus_spr_hide(u8 slot);
void plus_spr_apply(u8 slot);
void plus_spr_flush(void);
void plus_spr_upload(const u8* src_128);
void plus_spr_upload_exp(const u8* src_exp);
void plus_set_scroll(u8 sscr);
void plus_set_split(u8 line, u16 ssa);
void plus_set_pri(u8 line);
void plus_sfx_init(void);
void plus_sfx_play(u8 id);
void plus_sfx_stop(void);

#endif
