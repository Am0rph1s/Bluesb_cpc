#ifndef ENEMY_H
#define ENEMY_H

#include "cpctelera.h"

// Enemics walkers del nivell 1 (kinds DOS 8/15/19 -> op1): patrulla
// horitzontal + gravetat + gir en paret, 1:1 amb objects.c:op1.
// Tot el modul viu al BANC C6: blocs ZX0 a 0x4040, spawn a 0x4B14,
// cache de 6 celes a 0x4C00..0x57FF, dades a 0x5800 i codi a 0x5A00;
// el resident hi crida via call_banked (slots enemy_table.s) i li
// dona tiles via helpers centrals (CP-2.2: banked no niua).
#define ENEMY_N 26
#define ENEMY_W 16
#define ENEMY_HT 32
#define ENEMY_WB 8
#define ENEMY_FRAME_SIZE 512
#define ENEMY_FRAMES_BASE ((const u8*)0x4000)
// M1 v7: la taula de restauracio de tiles viu a C1 (descriptor a 0x76D8);
// ja no ocupa 0x4C20.. de C6.

void enemy_init(void);
void enemy_update(void);
void enemy_restore(u8 page);
void enemy_draw(u8 page);
u8   enemy_check_player_hit(i16 px, i16 py, u8 crouch);
u8   enemy_check_crate_hit(i16 cx, i16 cy, i16 cvx);
void enemy_room_exit(i16 px, i16 py);
// M1: clau del dirty-flag del sprite_restore_player (ASM al pak C6, slot 7).
void enemy_spr_key(u8 mode);
// M1: el paren la cinta (C5) i els repaints quan trepitgen la caixa del Jake.
extern u8 g_spr_tile_stomp;

#endif
