// ============================================================
// enemy.c - Walkers del nivell 1 (kinds DOS 8/15/19 -> op1), BANC C6
// ------------------------------------------------------------
// S'enllaÃ§a a 0x5A00 (darrere els frames a 0x4000) amb taula de
// salts fixa (engine/enemy_table.s): el resident hi crida via
// call_banked(0xC6, slot). El banc es C6 (no C2/C3): OUT(0x7F00,0xC2)
// penja la maquina i C3 reboota (vist 10/26); la imatge hi arriba
// per LDIR central, no pel motor. Les consultes de mapa son helpers
// CENTRALS (enemy_wall_q/enemy_floor_q a moving.c): el codi banked
// no pot niuar de banc (CP-2.2).
// OJO 10/26: sense crt0 al banc, els inicialitzadors statics NO
// s'instal.len (el blob es packed: _INITIALIZED no cau a _DATA).
// Tot l'estat mutable es ZERO (sense init) i en2_init (slot 3, 1
// crida post-carrega des del resident) omple spawn+owners.
// Patrulla horitzontal (6 px/frame = DOS 5 px/f @30fps a 25 Hz) +
// gravetat (mirall d'en Jake) + gir en paret + snap. Fons
// save/restore en POOL de 6 slots (3 per pagina): mai hi ha mes
// de 3 walkers visibles (mapa 1024 px, vista 160); si s'exhaureix
// es salta el draw (segur).
// Subsistema de projectils integrat (ou, bala, plat) amb buffer propi.
// Flip dinÃ mic sota demanda en ASM (estalvia 2.560 B de RAM).
// ============================================================
#include "cpctelera.h"
#include "moving.h"
#include "enemy.h"
#include "level_params.h"
#ifdef PLUS_BUILD
#include "plus_asic.h"
extern u16 g_cam_x_px, g_cam_y_px;
#endif

#define ENEMY_VX 24 // 3 px/frame @SUB8 (DOS 40>>3=5 DOSpx/f @30fps = 150 px/s; 3*2*25 = 150)
#define ENEMY_SUB 8
#define ENEMY_GRAV 24
#define ENEMY_VYMAX (15 * 8)

#define BG_SLOTS 6
#define BG_PAGESLOTS 3

typedef struct {
    i16 x;          // esquerra, px mon Mode 0
    i16 y8;         // cap, subpixels (SUB8)
    i8 dir;         // +1 dreta, -1 esquerra
    i16 vy;         // subpixels/frame
    u8 on_ground;
    u8 tick;
    u8 shoot_timer; // aturat per disparar (1:1 DOS)
    u8 dead;        // 0=viu, 1=tocat per caixa (cau lliure), 2=fora de pantalla
    i8 slot[2];     // slot de fons per pagina (-1 = no dibuixat)
} Enemy;

typedef struct {
    i16 x;
    i16 y8;
    u8 kind;
    u8 vx;
    u8 base_cell;
    u8 aim_cell;    // pose de tret (kind 4)
    u8 throw_cell;  // pose de llançament (kind 17)
} Spawn;

typedef struct {
    i16 x;
    i16 y8;
    i8 dir;         // REUTILITZAT: amplada del projectil en px (8 o 16)
    i16 vx;
    i16 vy;
    u8 kind;        // 0=inactiu, 4=bala, 9=plat, 10=ou, 26=coet L3, 27=bola L3
    u8 ht;          // alÃ§ada (bala=6, plat=11, ou=13)
    u8 row_offset;  // a la cela (bala=13, plat=19, ou=0)
    u8 cell;        // cela del projectil (13 = ou/bala/plat, 14 = coet, 15 = bola)
    u8 cooldown;
    u8 src_off;     // byte d'origen dins la fila (4 per 8 px, 0 per la bola)
    u8 drawn_byte_count[2];
    u8 drawn_row_count[2];
    u16 drawn_dst[2];
} Projectile;

// Estat a ZERO (sense init: veure capcalera) i en2_init (slot 3)
// omple l'spawn a runtime.
Enemy s_enemies[ENEMY_N];
Projectile s_proj;
#ifdef PLUS_BUILD
u16 s_plus_en_key[11];
static u8  s_plus_en_used;
#else
// 8 bytes Mode 0 per fila x 7 files = 56 B per pagina. La bola de L3 fa
// 16 px d'amplada, pero en Mode 0 segueix sent exactament 8 bytes per fila.
static u8 s_proj_bg[2][56];
#endif

// M1 v6: 1 si un enemic trepitja la caixa 16x30 del Jake. L'omple en2_update
// (que ja recorre els enemics actius) amb la posicio de pantalla del frame
// anterior (el marge de 15 px cobreix el lag) i el guard del dirty-flag el
// llegeix abans de saltar-se el restore+blit. Aixi evitem l'error persistent
// al lloc de la colisio (enemic dibuixat abans del Jake + save/restore creuat)
// amb ~0,05 ms en lloc de recórrer 26 enemics al frame quiet.
u8 g_en_overlap;

#ifndef PLUS_BUILD
// Pool de fons a BANC C6 0x7A00 (6x256 = 1536 B, 0x7A00..0x7FFF).
#define BG_BASE ((u16)0x7A00)
#define BG_SLOT(s) (BG_BASE + (((u16)((u8)(s))) << 8))
static i8 s_bg_owner[BG_SLOTS];
static u16 s_slot_dst[BG_SLOTS];
static u8 s_slot_span[BG_SLOTS];
static u8 s_slot_rows[BG_SLOTS];
#endif

// (10/30/26 P3) Els sprites girats JA NO fan servir un buffer de flip
// dedicat: la cela girada es desa a la MATEIXA cache ZX0 amb la clau
// 'cela | 0x80'. Aixi dos enemics girats amb celes diferents conviuen
// sense trepitjar-se i no es re-flipeja cap cela a cada frame.

extern u8 tile_type(u16 col, u16 row);
extern u8 tile_flags(u16 col, u16 row);
extern u8 is_floor_solid(u16 col, u16 row, i16 vy, u8 crouch);
extern u8 tile_wall_probe(u16 col, u16 row);

// Rutines rapides en ASM (engine/enemy_table.s):
extern void en2_flip_cell(const u8* src, u8* dst);
extern u8 s_en_visible[32];
extern u8 en2_build_visible(void);
#ifdef PLUS_BUILD
extern u8 s_en_active[32];
extern u8 en2_build_active(void);
#endif
#ifdef PLUS_BUILD
extern void en2_plus_draw_pair(u16 a, u16 b);
#endif
extern i8 en2_hit_box_fast(void);

// Descompressor ZX0 resident (Bloc 0; sempre mapejat, es pot cridar des de C6).
extern void zx0_decompress(const void* src, void* dst);

// ============================================================
// Cel·les d'enemic COMPRIMIDES amb ZX0 + cache de 6 slots (C6).
// Layout generat per tools/build.py (build_enemybank):
//   0x4000  taula de 16 punters absoluts (2 B per cela; 14 usades)
//   0x4040  blocs ZX0, un flux INDEPENDENT per cela (permet salt directe)
//   0x4B14  s_spawn (234 B) fins 0x4BFD
//   0x4C00  cache: 6 slots de 512 B (scratch) fins 0x5800
//   0x5800  estat: cela dins cada slot (0xFF = buit), next i comptador
// El codi i les dades de C6 no es mouen; s'alliberen ~2,5 KB de frames.
// Cost: ~3,5 ms per cela descomprimida (ldir 21 T/byte a 4 MHz), pero
// nomes en fallada de cache (comptador a 0x39D9 per mesurar-ho a l'emu).
// ============================================================
#define ENEMY_CELLS        16
#define ENEMY_CELL_SIZE    512
#define SHOOT_CYCLE_FRAMES 28   // cicle complet 1:1 DOS (31 bucles DOS @30fps = ~28 frames @25Hz)
#define AIM_FRAMES         24   // wind-up de tret 1:1 DOS (12 frames = ~0,48 s fins l'alliberament)
#define ENEMY_CELL_TABLE   ((const u8*)0x4000)
#ifndef PLUS_BUILD
#define ENEMY_CACHE_BASE   ((u8*)0x4C00)
#define ENEMY_CACHE_SLOTS  6
#define EN2_NEXT(v) do { (v)++; if ((v) == ENEMY_CACHE_SLOTS) (v) = 0; } while (0)
static u8 s_cache_who[ENEMY_CACHE_SLOTS];
static u8 s_cache_next;
static const u8* en2_cell(u8 cell, u8 flip) {
    u8 s, key, opp;
    if (cell >= ENEMY_CELLS) cell = 0;
    key = flip ? (u8)(cell | 0x80) : cell;
    opp = 0xFF;
    for (s = 0; s < ENEMY_CACHE_SLOTS; s++) {
        if (s_cache_who[s] == key)
            goto found;
        if (s_cache_who[s] == (u8)(key ^ 0x80)) opp = s;
    }
    s = s_cache_next;
    if (s == opp) EN2_NEXT(s);
    s_cache_next = s;
    EN2_NEXT(s_cache_next);
    if (opp != 0xFF) {
        en2_flip_cell(ENEMY_CACHE_BASE + ((u16)opp << 9),
                      ENEMY_CACHE_BASE + ((u16)s << 9));
    } else if (flip) {
        u8 t = s_cache_next;
        if (t == s) EN2_NEXT(t);
        s_cache_next = t;
        EN2_NEXT(s_cache_next);
        zx0_decompress((const void*)(*(const u16*)
                       (ENEMY_CELL_TABLE + ((u16)cell << 1))),
                       ENEMY_CACHE_BASE + ((u16)t << 9));
        s_cache_who[t] = cell;
        en2_flip_cell(ENEMY_CACHE_BASE + ((u16)t << 9),
                      ENEMY_CACHE_BASE + ((u16)s << 9));
    } else {
        zx0_decompress((const void*)(*(const u16*)
                       (ENEMY_CELL_TABLE + ((u16)cell << 1))),
                       ENEMY_CACHE_BASE + ((u16)s << 9));
    }
    s_cache_who[s] = key;
    g_enemy_decomp_cnt++;
found:
    return ENEMY_CACHE_BASE + ((u16)s << 9);
}
#endif

#ifdef PLUS_BUILD
#define s_spawn ((const Spawn*)0xF000)
#else
#define s_spawn ((const Spawn*)0x4B14)
#endif




void en2_room_exit(void);

static const u8 s_proj_spec[9][7] = {
    /* key, kind, ht, off, dy, cell, src_off */
    { 250, 26,  9, 13,  6, 14, 8 }, // L3 bazuka (kind 26)
    {  10, 27,  7, 13, 25, 15, 0 }, // L3 presidiari (throw_cell 10)
    { 251,  4,  6, 13,  8, 13, 4 }, // policia (kind 4)
    {   5,  9,  7, 23, 16, 13, 2 }, // L5 cambrera (throw_cell 5)
    {  12, 21,  7,  0,  8, 13, 4 }, // L2 pistola pneumatica (throw_cell 12)
    {   6, 13,  9,  7,  5, 13, 4 }, // L2 mecanic (throw_cell 6)
    {   9, 14, 11, 16,  3, 13, 4 }, // L2 obrer (throw_cell 9)
    {   8, 17,  8,  4,  6, 13, 4 }, // L5 hippie (throw_cell 8)
    {   0,  9, 11, 19,  8, 13, 4 }, // defecte: L1 cambrera
};

void en2_init(void) {
    u8 i;
    Enemy* e = s_enemies;
    const Spawn* sp = s_spawn;
#ifndef PLUS_BUILD
    // M1: en2_init_lut() eliminat (la LUT de flip ja no existeix: el gir
    // es calcula al moment amb la mateixa formula — veure enemy_table.s).
    for (i = 0; i < ENEMY_CACHE_SLOTS; i++) s_cache_who[i] = 0xFF;
    s_cache_next = 0;
#endif
    g_enemy_decomp_cnt = 0;
    for (i = 0; i < ENEMY_N; i++, e++, sp++) {
        e->x = sp->x;
        e->y8 = sp->y8;
        e->dir = (sp->vx == 0) ? -1 : 1;
        e->vy = 0;
        // Els estatics tambe han de CAURE al terra (DOS: tots els objectes
        // tenen yacc=2). El tipus 4 amb vx=0 (pistola de L3) naixia flotant
        // i podia quedar encastat dins un mur.
        e->on_ground = (sp->kind == 8 || sp->kind == 19) ? 1 : 0;
        e->tick = 0;
        e->shoot_timer = 0;
        e->dead = 0;
    }
    s_proj.cooldown = 0;
    s_proj.cell = 13;
    s_proj.dir = 8;
    s_proj.src_off = 4;
    en2_room_exit();
}

// Y: gravetat + snap al terra (mateix que en Jake, alcada 32). Retorna la
// nova y en pixels. Es treu del bucle per poder-lo reutilitzar pels enemics
// estatics (tipus 11 de L2), que no es mouen en X pero si que cauen.
static i16 en2_fall(Enemy* e, i16 y, u8 kind) {
    if (!e->on_ground) {
        i16 prev_feet = (i16)(y + ENEMY_HT);
        i16 feet;
        u8 trow;
        e->vy = (i16)(e->vy + ENEMY_GRAV);
        if (e->vy > ENEMY_VYMAX) e->vy = ENEMY_VYMAX;
        e->y8 = (i16)(e->y8 + e->vy);
        y = (i16)(e->y8 >> 3);
        feet = (i16)(y + ENEMY_HT);
        trow = (u8)(feet >> 4);
        if (e->vy >= 0 && trow < s_lv.map_h) {
            // Columna del CENTRE (xpos16 a DOS), no les del cos.
            u16 cc = (u16)((e->x + 8) >> 3);
            i16 surf = (i16)(trow << 4);
            if (is_floor_solid(cc, trow, 0, 0) &&
                prev_feet <= surf && feet >= surf) {
                e->y8 = (i16)((surf - ENEMY_HT) << 3);
                if (kind == 25) {
                    // 1:1 DOS object_func_op18: yfriction = 2 (hop continu de 2 px)
                    e->vy = -40;
                    e->on_ground = 0;
                } else if (kind == 28 || kind == 29) {
                    // 1:1 DOS object_func_op12 (T27/T29/T31): yfriction = 8 (~18-20 px d'alçada, a l'abast de la caixa)
                    e->vy = -96;
                    e->on_ground = 0;
                } else {
                    e->vy = 0;
                    e->on_ground = 1;
                }
            }
        }
    } else {
        u8 trow = (u8)((y + ENEMY_HT) >> 4);
        if (trow < s_lv.map_h) {
            u16 cc = (u16)((e->x + 8) >> 3);
            if (!is_floor_solid(cc, trow, 0, 0)) {
                e->on_ground = 0;
            }
        }
    }
    return y;
}

void en2_update(void) {
#ifdef PLUS_BUILD
    u8 i, n;
#else
    u8 i;
#endif
    g_en_view_x = (i16)(g_cam_x4 << 2);
    g_en_view_y = (i16)(g_cam_row << 3);
    g_en_jake_x = (i16)(s_px8 >> 3);
    g_en_jake_y = (i16)(s_py8 >> 3);
    g_en_overlap = 0;

#ifdef PLUS_BUILD
    g_en_act_xmin = (i16)(g_en_view_x - 78);
    g_en_act_ymin8 = (i16)((g_en_view_y - 132) << 3);

    n = en2_build_active();
    for (i = 0; i < n; i++) {
        u8 idx = s_en_active[i];
        Enemy* e = &s_enemies[idx];
        const Spawn* sp = &s_spawn[idx];
#else
    Enemy* e = s_enemies;
    const Spawn* sp = s_spawn;
    g_en_act_xmin = (i16)(g_en_view_x - 78);
    g_en_act_ymin8 = (i16)((g_en_view_y - 132) << 3);

    for (i = 0; i < ENEMY_N; i++, e++, sp++) {
        if ((u16)(sp->x - g_en_act_xmin) > 300 ||
            (u16)(sp->y8 - g_en_act_ymin8) > (450 << 3))
            continue;
#endif

        // M1 v6: marca si aquest enemic trepitja la caixa del Jake.
        // Coordenades de MON pels dos (g_en_jake_x/y = s_px8>>3/s_py8>>3):
        // barrejar pantalla (s_mn_dsy) amb mon (e->y8>>3) feia que el check
        // Y no coincidis mai i el guard no s'activava (error persistent al
        // lloc de la colisio, vist en test real 21/11).
        if ((u16)(e->x - g_en_jake_x + 15) < 31u &&
            (u16)((e->y8 >> 3) - g_en_jake_y + 31) < 61u)
            g_en_overlap = 1;

        if (e->dead) {
            if (e->dead == 1) {
                e->x = (i16)(e->x + (e->dir > 0 ? 3 : -3));
                e->vy = (i16)(e->vy + ENEMY_GRAV);
                e->y8 = (i16)(e->y8 + e->vy);
                if ((i16)(e->y8 >> 3) > (g_en_view_y + 180)) {
                    e->dead = 2;
                }
            }
            continue;
        }

        g_en_y = (i16)(e->y8 >> 3);

        u8 in_range = 0;
        if (sp->kind == 4 || sp->kind == 17 || sp->kind == 21 || sp->kind == 23 || sp->kind == 26) {
            // 1:1 DOS: op2 (policia), op10 (cambrera/llançador), op7, op4 (bazuka L3)
            // i op11 (presidiari L3, via throw_cell == 10); cap exigeix encarament previ.
            g_en_dy = g_en_jake_y - g_en_y;
            g_en_dx_jake = g_en_jake_x - e->x;
            u8 is_cop = (sp->kind == 4);
            u8 is_throw = (sp->kind == 21);
            i16 max_y = (is_cop || sp->kind == 23) ? 20 : 10;
            i16 min_y = is_cop ? -60 : -30;
            i16 max_x = is_cop ? 40 : (is_throw ? 40 : 80);
            if (sp->kind == 26) {
                // 1:1 DOS object_func_op3 (op4, bazuka): ydist<=20 && >-160 &&
                // xdist<160; NO exigeix encarament previ.
                max_y = 20;
                min_y = -160;
                max_x = 160;
            } else if (sp->throw_cell == 10) {
                // 1:1 DOS object_func_op10 (op11, presidiari): ydist<=10,
                // |xdist|<160; NO exigeix encarament previ.
                max_y = 10;
                min_y = -160;
                max_x = 160;
            }
            if (g_en_dy <= max_y && g_en_dy >= min_y &&
                (u16)(g_en_dx_jake + max_x - 1) < (u16)((max_x << 1) - 1)) {
                in_range = 1;
                // 1:1 DOS: gira encarant en Jake immediatament quan entra en rang
                e->dir = (g_en_dx_jake >= 0) ? 1 : -1;
                if (!e->shoot_timer) {
                    if (!s_proj.kind && !s_proj.cooldown) {
                        e->shoot_timer = SHOOT_CYCLE_FRAMES;
                    } else {
                        e->shoot_timer = 1;
                    }
                }
            }
        } else if (sp->kind == 31) {
            // 1:1 DOS object_func_op1 (objects.c:23-40): atura a curta distancia
            // i gira cap a en Jake si esta per sobre (dy < -50).
            g_en_dy = g_en_jake_y - g_en_y;
            g_en_dx_jake = g_en_jake_x - e->x;
            if (g_en_dy <= 10 && (u16)(g_en_dx_jake + 12) < 25u) {
                if (g_en_dy > -20) {
                    in_range = 1;
                    e->shoot_timer = 2;
                } else if (g_en_dy < -50) {
                    e->dir = (g_en_dx_jake < 0) ? -1 : 1;
                }
            }
        }

        if (e->shoot_timer) {
            e->shoot_timer--;
            g_en_dx = 0;
            g_en_nx = e->x;
            if (e->shoot_timer == (SHOOT_CYCLE_FRAMES - (AIM_FRAMES / 2))) {
                if (!s_proj.kind && !s_proj.cooldown) {
                    u8 key = (sp->kind == 26) ? 250 : ((sp->kind == 4) ? 251 : sp->throw_cell);
                    const u8* ps = s_proj_spec[0];
                    while (ps[0] && ps[0] != key) ps += 7;
                    s_proj.kind = ps[1];
                    s_proj.ht = ps[2];
                    s_proj.row_offset = ps[3];
                    s_proj.cell = ps[5];
                    s_proj.src_off = ps[6];
                    s_proj.dir = (ps[1] == 27) ? 16 : 8;
                    s_proj.y8 = (i16)((g_en_y + ps[4]) << 3);
                    // Per a la bola, el centre DOS passa de centre enemic a
                    // centre +/-16; convertint centre->vora CPC dona +/-8.
                    s_proj.x = (i16)(e->x + ((e->dir > 0) ?
                                 ((s_proj.kind == 27) ? 8 : 16) :
                                 ((s_proj.kind == 27) ? -8 : 0)));
                    {
                        // 1:1 DOS level.c:1407: velocitat inicial +/-32 (4 CPC px/f).
                        s_proj.vx = (e->dir > 0) ? 32 : -32;
                    }
                    s_proj.vy = 0;
                    s_proj.cooldown = (SHOOT_CYCLE_FRAMES - (AIM_FRAMES / 2));
                }
            }
        } else if (in_range) {
            g_en_dx = 0;
            g_en_nx = e->x;
        } else {
            g_en_dx = (i16)(sp->vx >> 3);
            if (e->dir < 0) g_en_dx = (i16)-g_en_dx;
            g_en_nx = (i16)(e->x + g_en_dx);
        }

        if (sp->kind == 22) {
            // Estatic pur (type 11 de L2 / cambrera estatica de L1)
        } else if (sp->kind == 30) {
            // 1:1 DOS object_func_op14 (objects.c:303-336): aranya L4 puja/baixa pel fil
            if (e->dir > 0) {
                if (e->on_ground < 25) {
                    e->on_ground++;
                } else {
                    u16 ccol = (u16)((e->x + 8) >> 3);
                    u16 frow = (u16)(((g_en_y + ENEMY_HT) >> 4) + 1);
                    if (frow >= s_lv.map_h || tile_type(ccol, frow) != 0) {
                        e->dir = -1;
                        e->on_ground = 1;
                    } else {
                        e->y8 = (i16)(e->y8 + 16);
                    }
                }
            } else {
                if (e->on_ground < 10) {
                    e->on_ground++;
                } else if (e->y8 <= sp->y8) {
                    e->y8 = sp->y8;
                    e->dir = 1;
                    e->on_ground = 1;
                } else {
                    e->y8 = (i16)(e->y8 - 16);
                }
            }
        } else if (sp->vx == 0) {
            // Estatic (ex: policia repla ascensors)
            g_en_dy = g_en_jake_y - g_en_y;
            if (g_en_dy >= -24 && g_en_dy <= 32) {
                g_en_dx_jake = g_en_jake_x - e->x;
                if (g_en_dx_jake < -16) e->dir = -1;
                else if (g_en_dx_jake > 16) e->dir = 1;
            } else if ((e->tick & 127) == 0) {
                e->dir = (i8)-e->dir;
            }
        } else if ((sp->kind & ~1) == 8 || sp->kind == 19) {
            if (sp->kind != 19) {
                u16 frow = (u16)(((e->y8 >> 3) + ENEMY_HT - 4) >> 4);
                u16 cchk = (u16)((g_en_nx + (e->dir > 0 ? 16 : 0)) >> 3);
                u8 tt = (frow < s_lv.map_h && cchk < s_lv.map_w) ? tile_type(cchk, frow) : 1;
                if (tt != 11) {
                    e->dir = (i8)-e->dir;
                } else {
                    e->x = g_en_nx;
                }
            } else {
                u16 frow = (u16)(((e->y8 >> 3) + ENEMY_HT) >> 4);
                u16 cchk = (u16)((e->x + (e->dir > 0 ? 24 : -8)) >> 3);
                if (tile_type(cchk, frow) != 1) e->dir = (i8)-e->dir;
                if (e->dir > 0) {
                    e->vy += 10;
                    if (e->vy > 48) e->vy = 48;
                } else {
                    e->vy -= 10;
                    if (e->vy < -48) e->vy = -48;
                }
                e->x = (i16)(e->x + (e->vy >> 4));
            }
            e->on_ground = 1;
            if (sp->kind != 19) e->vy = 0;
        } else {
            // WALKERS (Iaia 15, Policia 4, Granger 18, Cambrera 17, Rocker 20):
            if (g_en_nx < 0) { g_en_nx = 0; e->dir = 1; }
            if (g_en_nx > (i16)(s_lv.map_w_px - ENEMY_W)) { g_en_nx = (i16)(s_lv.map_w_px - ENEMY_W); e->dir = -1; }
            {
                u8 frow = (u8)((g_en_y + ENEMY_HT) >> 4);
                u8 brow = (u8)((g_en_y + ENEMY_HT - 1) >> 4);
                u8 c2row = (u8)((g_en_y + ENEMY_HT - 2) >> 4);
                u16 ccol = (u16)((e->x + 8) >> 3);
                u16 pcol = (u16)(ccol + (e->dir > 0 ? 2 : -2));
                u16 acol = (u16)((g_en_nx + (e->dir > 0 ? 11 : 4)) >> 3);
                u8 bit = (u8)(e->dir > 0 ? 1 : 2);
                u8 tt_pf = tile_type(pcol, frow);
                u8 tt_pb = tile_type(pcol, brow);
                // 1:1 DOS objects.c: només gira si el tile als peus (ypos16 -> brow) és tipus 1
                u8 turn = (u8)(tt_pb == 1);
                if (sp->kind == 21 && (tt_pf == 12 || tt_pb == 12)) turn = 1;
                if (!turn) {
                    u8 p = tile_wall_probe(acol, brow);
                    if ((p & (u8)(0x80 | bit)) ||
                        (c2row != brow && (tile_wall_probe(acol, c2row) & (u8)(0x80 | bit))) ||
                        (tile_wall_probe(acol, (u8)((g_en_y + 8) >> 4)) & 0x80)) {
                        turn = 1;
                    }
                }
                if (!e->shoot_timer && !in_range) {
                    if (turn) {
                        e->dir = (i8)-e->dir;
                    } else {
                        e->x = g_en_nx;
                    }
                }
            }
            g_en_y = en2_fall(e, g_en_y, sp->kind);
        }

        if (sp->vx == 0 && sp->kind != 8 && sp->kind != 19 && sp->kind != 30) {
            g_en_y = en2_fall(e, g_en_y, sp->kind);
        }

        if (!s_proj.kind && !s_proj.cooldown) {
            if (sp->kind == 19) {
                if ((u16)(g_en_jake_y - g_en_y + 60) <= 160u &&
                    (u16)(g_en_jake_x - e->x + 44) < 89u) {
                    s_proj.kind = 10;
                    s_proj.cell = 13;
                    s_proj.dir = 8;
                    s_proj.src_off = 4;
                    s_proj.ht = 13;
                    s_proj.row_offset = 0;
                    s_proj.x = (i16)(e->x + 4);
                    s_proj.y8 = (i16)((g_en_y + 19) << 3);
                    s_proj.vx = 0;
                    s_proj.vy = 64;
                    s_proj.cooldown = 20;
                }
            }
        }

        e->tick++;
    }

    if (s_proj.cooldown) s_proj.cooldown--;
    if (s_proj.kind) {
        s_proj.x = (i16)(s_proj.x + (s_proj.vx >> 3));
        s_proj.y8 = (i16)(s_proj.y8 + s_proj.vy);
        if (s_proj.kind != 10 && s_proj.kind != 27) {
            i8 vx = (i8)s_proj.vx;
            if (vx > 0 && vx < 96) s_proj.vx = (i16)(vx + 5);
            else if (vx < 0 && vx > -96) s_proj.vx = (i16)(vx - 5);
        }
        {
            g_en_y = (i16)(s_proj.y8 >> 3);
            if ((u16)(s_proj.x - g_en_view_x + 16) > 192u ||
                (u16)(g_en_y - g_en_view_y + 16) > 176u) {
                s_proj.kind = 0;
            }
        }
    }
}

#ifdef PLUS_BUILD
void en2_restore(void) {
}

static void en2_plus_slot_update(u8 slot, const u8* src, u8 cell, u8 flip, i16 sx, i16 sy, u8 max_rows) {
    if (sy >= 160 || (i16)(sy + max_rows) <= 0 || sx <= -16 || sx >= 160) {
        plus_spr_hide(slot);
        return;
    }
    u8 skip = (sy < 0) ? (u8)(-sy) : 0;
    i16 y_draw = (sy < 0) ? 0 : sy;
    u8 clip = max_rows - skip;
    if ((i16)(y_draw + clip) > 160) clip = (u8)(160 - y_draw);
    if (clip == 0) {
        plus_spr_hide(slot);
        return;
    }
    u16 key = ((u16)(cell & 0x3Fu) << 9) | ((u16)flip << 8) | ((u16)(skip & 0x0Fu) << 4) | (u16)((clip - 1) & 0x0Fu);
    u8 cache_idx = (u8)(slot - 4);
    if (s_plus_en_key[cache_idx] != key) {
        s_plus_en_key[cache_idx] = key;
        g_plus_spr_slot = slot;
        g_plus_spr_flip = flip;
        g_plus_spr_clip = clip;
        g_plus_spr_grate = 0;
        plus_spr_upload(src + ((u16)skip << 3));
    }
    g_plus_spr_x = (i16)((sx << 2) + PLUS_SPR_X_OFF);
    g_plus_spr_y = (i16)(y_draw + PLUS_SPR_Y_OFF);
    g_plus_spr_mag = PLUS_SPR_MAG_M0;
    plus_spr_apply(slot);
}

void en2_draw(void) {
    u8 i, n, idx, used = 0;
    Enemy* e;
    const Spawn* sp;
    i16 cam_x = (i16)g_cam_x_px;
    i16 cam_y = (i16)g_cam_y_px;
    g_en_view_x = (i16)(g_cam_x4 << 2);
    g_en_view_y = (i16)(g_cam_row << 3);

    n = en2_build_visible();
    for (i = 0; i < n && used < 5; i++) {
        idx = s_en_visible[i];
        e = &s_enemies[idx];
        sp = &s_spawn[idx];
        i16 sy = (i16)((e->y8 >> 3) - cam_y);
        i16 sx = (i16)(e->x - cam_x);
        if (sy >= 160 || sy <= -32 || sx <= -16 || sx >= 160) continue;

        u8 cell = sp->base_cell;
        if (sp->kind == 31) {
            if (e->shoot_timer) cell = sp->aim_cell;
            else if (!e->dead) cell += (u8)((e->tick >> 2) & 1);
        } else if (e->shoot_timer > (SHOOT_CYCLE_FRAMES - AIM_FRAMES)) {
            if (sp->kind == 4 || sp->kind == 26) cell = sp->aim_cell;
            else if (sp->kind == 17 || sp->kind == 21 || sp->kind == 23) cell = sp->throw_cell;
        } else if (!e->dead && (sp->vx || sp->kind == 22) && !e->shoot_timer && cell != sp->aim_cell) {
            cell += (u8)((e->tick >> 2) & 1);
        }
        if (cell >= ENEMY_CELLS) cell = 0;
        {
            u8 flip = (u8)(e->dir < 0);
            u8 pack = (u8)((cell & 0x0Fu) | (flip << 4) | (used << 5));
            en2_plus_draw_pair((u16)(pack | ((u16)(u8)(sx + 16) << 8)),
                               (u16)(u8)(sy + 32));
            used++;
        }
    }
    for (; used < s_plus_en_used; used++) {
        u8 s_top = (u8)(4 + (used << 1));
        plus_spr_hide(s_top);
        plus_spr_hide((u8)(s_top + 1));
    }
    s_plus_en_used = used;

    if (s_proj.kind) {
        u8 flip = (u8)(s_proj.vx < 0);
        u8 adj = (flip && (u8)s_proj.dir == 8) ? (u8)(8 - s_proj.src_off) : s_proj.src_off;
        i16 psx = (i16)(s_proj.x - cam_x - adj);
        i16 psy = (i16)((s_proj.y8 >> 3) - cam_y);
        u8 pcell = s_proj.cell;
        const u8* psrc = (const u8*)(0xE000u + ((u16)pcell << 8) + ((u16)s_proj.row_offset << 3));
        en2_plus_slot_update(14, psrc, pcell, flip, psx, psy, s_proj.ht);
    } else {
        plus_spr_hide(14);
    }
}
#else
// Reserva slot de fons per (enemic, pagina): existent o lliure; -1 si ple.
static i8 en2_slot(i8 idx, u8 page) {
    u8 k;
    i8 s = s_enemies[(u8)idx].slot[page];
    if (s >= 0) return s;
    for (k = 0; k < BG_PAGESLOTS; k++) {
        s = (i8)((page ? 3 : 0) + k);
        if (s_bg_owner[(u8)s] < 0) {
            s_bg_owner[(u8)s] = idx;
            s_enemies[(u8)idx].slot[page] = s;
            return s;
        }
    }
    return -1;
}

void en2_restore(void) {
    u8 page = (u8)bc_a;
    u8 k;
    if (page > 1) return;

    // 1. Restaura projectil:
    if (s_proj.drawn_row_count[page]) {
        g_moving_dst = s_proj.drawn_dst[page];
        g_moving_background = (u16)s_proj_bg[page];
        g_moving_span = s_proj.drawn_byte_count[page];
        g_moving_rows = s_proj.drawn_row_count[page];
        moving_restore_box();
        s_proj.drawn_row_count[page] = 0;
    }

    // 2. Restaura walkers LIFO:
    for (k = BG_PAGESLOTS; k > 0; k--) {
        i8 s = (i8)((page ? 3 : 0) + (k - 1));
        i8 idx = s_bg_owner[(u8)s];
        if (idx < 0) continue;
        g_moving_dst = s_slot_dst[(u8)s];
        g_moving_background = BG_SLOT(s);
        g_moving_span = s_slot_span[(u8)s];
        g_moving_rows = s_slot_rows[(u8)s];
        moving_restore_box();
        s_enemies[(u8)idx].slot[page] = -1;
        s_bg_owner[(u8)s] = -1;
    }
}

static u8 en2_clip_box(i16 wx, u8 ww, i16 wy, u8 wh) {
    i16 wx1 = (i16)(wx + (i16)ww);
    i16 wy1 = (i16)(wy + (i16)wh);
    i16 vx1 = (i16)(g_en_view_x + 160);
    i16 vy1 = (i16)(g_en_view_y + 160);
    g_en_clip_x0 = wx > g_en_view_x ? wx : g_en_view_x;
    g_en_clip_x1 = wx1 < vx1 ? wx1 : vx1;
    g_en_clip_y0 = wy > g_en_view_y ? wy : g_en_view_y;
    g_en_clip_y1 = wy1 < vy1 ? wy1 : vy1;
    if (g_en_clip_x0 >= g_en_clip_x1 || g_en_clip_y0 >= g_en_clip_y1) return 0;
    g_en_start_byte = (u8)((g_en_clip_x0 - wx) >> 1);
    g_en_byte_count = (u8)((g_en_clip_x1 - g_en_clip_x0) >> 1);
    g_en_start_row = (u8)(g_en_clip_y0 - wy);
    g_en_row_count = (u8)(g_en_clip_y1 - g_en_clip_y0);
    return (u8)(g_en_byte_count && g_en_row_count);
}

static void en2_draw_projectile(u8 page) {
    // La bola del presidiari (kind 27) es el frame SQV 22 complet:
    // 32 px DOS -> 16 px Mode 0. La resta de projectils fan 8 px.
    u8 proj_w = (u8)s_proj.dir;
    u8 flip = (u8)(s_proj.vx < 0);
    // Finestra de 8 px dins la cela de 16 bytes: en girar (flip), passa de
    // [s, s+8) a [8-s, 16-s).
    u8 src_off = (flip && proj_w == 8) ? (u8)(8 - s_proj.src_off) : s_proj.src_off;
    g_en_y = (i16)(s_proj.y8 >> 3);
    if (en2_clip_box(s_proj.x, proj_w, g_en_y, s_proj.ht)) {
        // Projectils de 8 px: byte 4 de la cela (px 8..15).
        // Bola de 16 px: byte 0, sense offset.
        const u8* frame = en2_cell(s_proj.cell, flip)
            + (((u16)s_proj.row_offset + g_en_start_row) << 4)
            + src_off + (g_en_start_byte << 1);

        g_moving_dst = (u16)ring_address(page, g_en_clip_x0, g_en_clip_y0);
        s_proj.drawn_dst[page] = g_moving_dst;
        g_moving_background = (u16)s_proj_bg[page];
        g_moving_sprite = (u16)frame;
        g_moving_span = g_en_byte_count;
        g_moving_rows = g_en_row_count;
        g_moving_spr_skip = (u8)(16 - (g_en_byte_count << 1));
        moving_blit_box();

        s_proj.drawn_byte_count[page] = g_en_byte_count;
        s_proj.drawn_row_count[page] = g_en_row_count;
    }
}

void en2_draw(void) {
    u8 page = (u8)bc_a;
    u8 i, n, idx;
    Enemy* e;
    const Spawn* sp;
    g_en_view_x = (i16)(g_cam_x4 << 2);
    g_en_view_y = (i16)(g_cam_row << 3);
    if (page > 1) return;

    // 1. Dibuixa walkers. El broadphase de 26 entrades viu en ASM i
    // deixa nomes els candidats que superaven dead/slot/range-X en C.
    n = en2_build_visible();
    for (i = 0; i < n; i++) {
        const u8* frame;
        i8 s;
        idx = s_en_visible[i];
        e = &s_enemies[idx];
        sp = &s_spawn[idx];
        g_en_y = (i16)(e->y8 >> 3);
        if (!en2_clip_box(e->x, ENEMY_W, g_en_y, ENEMY_HT)) continue;
        s = en2_slot((i8)idx, page);
        if (s < 0) continue; // pool ple: segur

        // Seleccio de cela i flip dinamic amb cache de cela:
        {
            u8 cell = sp->base_cell;
            if (sp->kind == 31) {
                if (e->shoot_timer) cell = sp->aim_cell;
                else if (!e->dead) cell += (u8)((e->tick >> 2) & 1);
            } else if (e->shoot_timer > (SHOOT_CYCLE_FRAMES - AIM_FRAMES)) {
                if (sp->kind == 4 || sp->kind == 26) cell = sp->aim_cell;
                else if (sp->kind == 17 || sp->kind == 21 || sp->kind == 23) cell = sp->throw_cell;
            } else if (!e->dead && (sp->vx || sp->kind == 22) && !e->shoot_timer && cell != sp->aim_cell) {
                cell += (u8)((e->tick >> 2) & 1);
            }
            frame = en2_cell(cell, (u8)(e->dir < 0));
        }

        g_moving_dst = (u16)ring_address(page, g_en_clip_x0, g_en_clip_y0);
        s_slot_dst[(u8)s] = g_moving_dst;
        g_moving_background = BG_SLOT(s);
        g_moving_sprite = (u16)(frame + ((u16)g_en_start_row << 4) + (g_en_start_byte << 1));
        g_moving_span = g_en_byte_count;
        g_moving_rows = g_en_row_count;
        g_moving_spr_skip = (u8)(16 - (g_en_byte_count << 1));
        moving_blit_box();

        s_slot_span[(u8)s] = g_en_byte_count;
        s_slot_rows[(u8)s] = g_en_row_count;
    }

    // 2. Dibuixa projectil si esta actiu:
    if (s_proj.kind && !s_proj.drawn_row_count[page])
        en2_draw_projectile(page);
}
#endif

// Parametres propis del hit-check: no poden clavar bc_* perque
// en2_check_crate_hit necessita bc_c (cvx) després de la crida.
extern u16 s_hit_xmin, s_hit_ymin, s_hit_ymax;
extern u8 s_hit_xw, s_hit_use_he;

static i8 en2_hit_box(i16 xmin, u8 xw, i16 ymin, i16 ymax, u8 use_he) {
    s_hit_xmin = xmin;
    s_hit_xw = xw;
    s_hit_ymin = ymin;
    s_hit_ymax = ymax;
    s_hit_use_he = use_he;
    return en2_hit_box_fast();
}

void en2_check_player_hit(void) {
    i16 jake_top = (u8)bc_c ? (i16)((i16)bc_b + 18) : (i16)((i16)bc_b + 4);
    bc_r = 0;

    // 1. Projectil (bala, plat, ou, coet, bola):
    if (s_proj.kind) {
        u8 proj_w = (u8)s_proj.dir;
        u8 is_ball = (s_proj.kind == 27);
        u8 x_hit = is_ball
            ? (u8)((u16)(s_proj.x - (i16)bc_a + 20) < 40)
            : (u8)((u16)(s_proj.x - (i16)bc_a + proj_w) < (u8)(proj_w + 16));
        if (x_hit) {
            i16 proj_y = (i16)(s_proj.y8 >> 3);
            i16 jake_bottom = (i16)((i16)bc_b + 32);
            i16 proj_bottom = (i16)(proj_y + s_proj.ht);
            if (proj_bottom > jake_top && proj_y < jake_bottom) {
                s_proj.kind = 0;
                bc_r = 1;
                return;
            }
        }
    }

    // 2. Walkers / Enemics (nomes els de classe 2: el peix es decoracio).
    if (en2_hit_box((i16)((i16)bc_a - 9), 19, jake_top, (i16)((i16)bc_b + 30), 1) >= 0) {
        bc_r = 1;
    }
}

void en2_check_crate_hit(void) {
    i8 idx = en2_hit_box((i16)((i16)bc_a - 13), 19, (i16)bc_b, (i16)((i16)bc_b + 16), 1);
    bc_r = 0;
    if (idx >= 0) {
        Enemy* e = &s_enemies[(u8)idx];
        e->dead = 1;
        e->dir = ((i16)bc_c > 0) ? 1 : -1;
        e->vy = -48; // Impuls vertical amunt 1:1 DOS yfriction=12 (6 px/frame)
        e->on_ground = 0;
        bc_r = 1;
    }
}

void en2_room_exit(void) {
    u8 i;
    Enemy* e = s_enemies;

#ifdef PLUS_BUILD
    s_plus_en_used = 0;
    for (i = 0; i < 11; i++) {
        s_plus_en_key[i] = 0xFFFFu;
        plus_spr_hide((u8)(4 + i));
    }
#else
    for (i = 0; i < BG_SLOTS; i++) s_bg_owner[i] = -1;
#endif
    for (i = 0; i < ENEMY_N; i++, e++) {
        e->slot[0] = -1;
        e->slot[1] = -1;
    }
    s_proj.drawn_row_count[0] = 0;
    s_proj.drawn_row_count[1] = 0;
    s_proj.kind = 0;
}
