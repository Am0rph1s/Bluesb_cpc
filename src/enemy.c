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
// 8 bytes Mode 0 per fila x 7 files = 56 B per pagina. La bola de L3 fa
// 16 px d'amplada, pero en Mode 0 segueix sent exactament 8 bytes per fila.
static u8 s_proj_bg[2][56];

// Bit 2: overlap with Jake after this update. Keep it through the next
// two frames so both video pages restore Jake before the enemy background.
u8 g_en_overlap;

// Pool de fons a BANC C6 0x7A00 (6x256 = 1536 B, 0x7A00..0x7FFF).
#define BG_BASE ((u16)0x7A00)
#define BG_SLOT(s) (BG_BASE + (((u16)((u8)(s))) << 8))
i8 s_bg_owner[BG_SLOTS];
static u16 s_slot_dst[BG_SLOTS];
static u8 s_slot_span[BG_SLOTS];
static u8 s_slot_rows[BG_SLOTS];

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
#define SHOOT_CYCLE_FRAMES 18   // cicle complet 1:1 DOS (~1,0 s @17-18 fps)
#define AIM_FRAMES         14   // wind-up de tret 1:1 DOS (~0,40 s fins l'alliberament)
#define ENEMY_CELL_TABLE   ((const u8*)0x4000)
// M1 v7: 6 slots (0x4C00..0x57FF). Un shooter sol ja usa 4 claus
// (2 walk + aim + projectil); amb un altre enemic visible son 5-6 i la
// cache de 4 no donava cap hit (6 fallades/cicle, amb gir de 512 B).
// La taula de restore del nivell s'ha mogut a C1 per alliberar 0x4C00..0x5000.
#define ENEMY_CACHE_BASE   ((u8*)0x4C00)
#define ENEMY_CACHE_SLOTS  6
// Modul 6 sense `%` (car): inc + cp 6 + jr nz + xor a, com a sentencia
// (evita la doble avaluacio del ternari, que feia créixer 64 B el C6).
#define EN2_NEXT(v) do { (v)++; if ((v) == ENEMY_CACHE_SLOTS) (v) = 0; } while (0)
u8 s_cache_who[ENEMY_CACHE_SLOTS];
u8 s_cache_next;
// Retorna la cela 'cell', girada horitzontalment si flip != 0. Les celes
// girades es cachegen igual que les normals (clau = cell | 0x80), aixi que
// nomes es descomprimeixen i giren un cop; els frames seguents les troben
// a la cache. Si cal girar i no tenim la versio oposada, es descomprimeix
// la cela font a un slot lliure de la cache (t) i es gira directament
// cap al slot de desti s. El slot t queda registrat amb cell (sense flip).
extern const u8* en2_cell(u8 cell, u8 flip);
const u8* en2_cell_miss(u8 key, u8 opp) {
    u8 s, cell = key & 15;
    u8* dst;
    s = s_cache_next;
    if (s == opp) EN2_NEXT(s);
    s_cache_next = s;
    EN2_NEXT(s_cache_next);
    dst = ENEMY_CACHE_BASE + ((u16)s << 9);
    if (opp != 0xFF) {
        // L'orientacio oposada ja es a la cache: nomes cal girar-la.
        en2_flip_cell(ENEMY_CACHE_BASE + ((u16)opp << 9), dst);
    } else {
        const void* src = (const void*)(*(const u16*)(ENEMY_CELL_TABLE + ((u16)cell << 1)));
        if (key & 0x80) {
            u8 t = s_cache_next;
            u8* td;
            if (t == s) EN2_NEXT(t);
            s_cache_next = t;
            EN2_NEXT(s_cache_next);
            td = ENEMY_CACHE_BASE + ((u16)t << 9);
            zx0_decompress(src, td);
            s_cache_who[t] = cell;
            en2_flip_cell(td, dst);
        } else {
            zx0_decompress(src, dst);
        }
    }
    s_cache_who[s] = key;
    g_enemy_decomp_cnt++;
    return dst;
}

// Taula d'spawn (20 slots L1). VALORS = FORMULA OFICIAL
// (docs/DOS_CPC_COORDINATES.md / AGENTS.md regla 4):
//   cpc_x = dos_x / 2 - 8   (vora esquerra; dos_x es el CENTRE a DOS)
//   cpc_y = dos_y - 32      (top; dos_y es la base dels peus a DOS)
// Generada amb `py -3 tools/dos_coord_converter.py --level 0`; el camp
// "slot DOS" del comentario es l'index de staticres.c del qual surt.
// Aterratge validat amb `py -3 tools/sim_enemies.py` (MAP0/TRIG0 reals).
// 3 iaies, 5 policies, 2 peixos, 3 ocells, 2 grangers, 1 cambrera, 4 rockers.
// M1 v7: 0x4B14 (abans 0x4B20) per deixar 0x4C00..0x57FF als 6 slots.
// Els blocs mes grans (VILLE) acaben a 0x4B11; el spawn 0x4B14..0x4BFD.
#define s_spawn ((const Spawn*)0x4B14)




extern void en2_room_exit(void);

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

// en2_next_active scans the 26 packed 9-byte spawn records at 0x4B14.
typedef char spawn_layout_check[(sizeof(Spawn) == 9 && ENEMY_N == 26) ? 1 : -1];
extern u8 en2_next_active(u8 first);

extern void en2_op1(Enemy* e, u16 max_vx);

void en2_update(void) {
    u8 i;
    g_en_view_x = (i16)(g_cam_x4 << 2);
    g_en_view_y = (i16)(g_cam_row << 3);
    g_en_jake_x = (i16)(s_px8 >> 3);
    g_en_jake_y = (i16)(s_py8 >> 3);
    g_en_overlap >>= 1;

    g_en_act_xmin = (i16)(g_en_view_x - 78);
    g_en_act_ymin8 = (i16)((g_en_view_y - 132) << 3);

    for (i = en2_next_active(0); i < ENEMY_N; i = en2_next_active(i + 1)) {
        Enemy* e = &s_enemies[i];
        const Spawn* sp = &s_spawn[i];
        u8 kind = sp->kind;

        if (e->dead) {
            if (e->dead == 1) {
                e->x = (i16)(e->x + (e->dir > 0 ? 3 : -3));
                e->vy = (i16)(e->vy + ENEMY_GRAV);
                e->y8 = (i16)(e->y8 + e->vy);
                if ((i16)(e->y8 >> 3) > (g_en_view_y + 180)) {
                    e->dead = 2;
                }
            }
            goto check_overlap;
        }

        g_en_y = (i16)(e->y8 >> 3);

        u8 in_range = 0;
        if (kind == 4 || kind == 17 || kind == 21 || kind == 23 || kind == 26) {
            i8 max_y = 10;
            i16 min_y = -30;
            u8 max_x = 80;
            if (kind == 4) { max_y = 20; min_y = -60; max_x = 40; }
            else if (kind == 21) { max_x = 40; }
            else if (kind == 23 || kind == 26) { max_y = 20; min_y = -160; }
            g_en_dy = g_en_jake_y - g_en_y;
            g_en_dx_jake = g_en_jake_x - e->x;
            if (g_en_dy <= max_y && g_en_dy >= min_y &&
                (u16)(g_en_dx_jake + max_x - 1) < (u16)((max_x << 1) - 1)) {
                in_range = 1;
                e->dir = (g_en_dx_jake >= 0) ? 1 : -1;
                if (!e->shoot_timer) {
                    e->shoot_timer = (!s_proj.kind && !s_proj.cooldown) ? SHOOT_CYCLE_FRAMES : 1;
                }
            }
        }

        if (kind == 31) {
            en2_op1(e, sp->vx);
        } else if (e->shoot_timer) {
            e->shoot_timer--;
            g_en_dx = 0;
            g_en_nx = e->x;
            if (e->shoot_timer == (SHOOT_CYCLE_FRAMES - (AIM_FRAMES / 2))) {
                if (!s_proj.kind && !s_proj.cooldown) {
                    u8 key = (kind == 26) ? 250 : ((kind == 4) ? 251 : sp->throw_cell);
                    const u8* ps = s_proj_spec[0];
                    while (ps[0] && ps[0] != key) ps += 7;
                    s_proj.kind = ps[1];
                    s_proj.ht = ps[2];
                    s_proj.row_offset = ps[3];
                    s_proj.cell = ps[5];
                    s_proj.src_off = ps[6];
                    s_proj.dir = (ps[1] == 27) ? 16 : 8;
                    s_proj.y8 = (i16)((g_en_y + ps[4]) << 3);
                    s_proj.x = (i16)(e->x + ((e->dir > 0) ?
                                 ((s_proj.kind == 27) ? 8 : 16) :
                                 ((s_proj.kind == 27) ? -8 : 0)));
                    {
                        i8 ivx = (s_proj.kind == 27) ? 16 : 32;
                        s_proj.vx = (e->dir > 0) ? ivx : (i16)-ivx;
                    }
                    s_proj.vy = 0;
                    s_proj.cooldown = 6;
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

        if (kind == 22) {
            // Estatic pur (type 11 de L2 / cambrera estatica de L1)
        } else if (kind == 30) {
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
        } else if ((u8)(kind - 8) < 3 || kind == 19) {
            if (kind != 19) {
                u16 frow = (u16)(((e->y8 >> 3) + ENEMY_HT - 4) >> 4);
                u16 cchk = (u16)((g_en_nx + (e->dir > 0 ? 16 : 0)) >> 3);
                u8 tt = (frow < s_lv.map_h && cchk < s_lv.map_w) ? tile_type(cchk, frow) : 1;
                if (tt != 11) {
                    e->dir = (i8)-e->dir;
                } else {
                    e->x = g_en_nx;
                }
                if (kind == 10) {
                    e->y8 += ((e->tick & 32) ? -6 : 6);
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
                if (!s_proj.kind && !s_proj.cooldown &&
                    (u16)(g_en_jake_y - g_en_y + 60) <= 160u &&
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
            e->on_ground = 1;
            if (kind != 19) e->vy = 0;
        } else {
            if (g_en_nx < 0) { g_en_nx = 0; e->dir = 1; if (kind == 31) e->shoot_timer = 0; }
            if (g_en_nx > (i16)(s_lv.map_w_px - ENEMY_W)) { g_en_nx = (i16)(s_lv.map_w_px - ENEMY_W); e->dir = -1; if (kind == 31) e->shoot_timer = 0; }
            if ((kind == 31) ? (g_en_dx != 0) : (!e->shoot_timer && !in_range)) {
                u8 rgt = (u8)(g_en_dx > 0);
                u8 frow = (u8)((g_en_y + ENEMY_HT) >> 4);
                u8 brow = (u8)((g_en_y + ENEMY_HT - 1) >> 4);
                u8 c2row = (u8)((g_en_y + ENEMY_HT - 2) >> 4);
                u16 ccol = (u16)((e->x + 8) >> 3);
                u16 pcol = (u16)(ccol + (rgt ? 2 : -2));
                u16 acol = (u16)((g_en_nx + (rgt ? 11 : 4)) >> 3);
                u8 bit = (u8)(rgt ? 1 : 2);
                u8 tt_pf = (kind == 21) ? tile_type(pcol, frow) : 0;
                u8 tt_pb = tile_type(pcol, brow);
                u8 turn = (u8)(tt_pb == 1);
                if (kind == 21 && (tt_pf == 12 || tt_pb == 12)) turn = 1;
                if (!turn) {
                    u8 p = tile_wall_probe(acol, brow);
                    if ((p & (u8)(0x80 | bit)) ||
                        (c2row != brow && (tile_wall_probe(acol, c2row) & (u8)(0x80 | bit))) ||
                        (tile_wall_probe(acol, (u8)((g_en_y + 8) >> 4)) & 0x80)) {
                        turn = 1;
                    }
                }
                if (turn) {
                    if (kind == 31) {
                        e->shoot_timer = 0;
                        if (rgt == (u8)(e->dir > 0)) e->dir = (i8)-e->dir;
                    } else {
                        e->dir = (i8)-e->dir;
                    }
                } else {
                    e->x = g_en_nx;
                }
            }
        }

        if ((u8)(kind - 8) >= 3 && kind != 19 && kind != 30) {
            g_en_y = en2_fall(e, g_en_y, kind);
        }

        e->tick++;

check_overlap:
        // Test the position en2_draw will use, including a falling enemy.
        if ((u16)(e->x - g_en_jake_x + 15) < 31u &&
            (u16)((e->y8 >> 3) - g_en_jake_y + 31) < 61u)
            g_en_overlap = 4;
    }

    if (s_proj.cooldown) s_proj.cooldown--;
    if (s_proj.kind) {
        // Ball only: accelerate by 5/8 px per tick (DOS 10/8 at half width).
        // Keep CPC cap and truncate both directions towards zero.
        __asm
            ld a, (_s_proj + 9)
            cp #27
            jr nz, 00981$
            ld hl, (_s_proj + 5)
            ld a,l
            bit 7,h
            jr z, 00982$
            neg
00982$:
            add a,#5
            cp #113
            jr c, 00983$
            ld a,#112
00983$:
            bit 7,h
            jr z, 00984$
            neg
            ld (_s_proj + 5),a
            add a,#7
            jr 00985$
00984$:
            ld (_s_proj + 5),a
00985$:
            ld l,a
            jr 00986$
00981$:
            ld hl, (_s_proj + 5)
00986$:
            .rept 3
            sra h
            rr l
            .endm
            ld de, (_s_proj)
            add hl,de
            ld (_s_proj),hl
        __endasm;
        s_proj.y8 = (i16)(s_proj.y8 + s_proj.vy);
        if (s_proj.kind != 10 && s_proj.kind != 27) {
            i8 vx = (i8)s_proj.vx;
            if (vx > 0 && vx < 112) s_proj.vx = (i16)(vx + 8);
            else if (vx < 0 && vx > -112) s_proj.vx = (i16)(vx - 8);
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

extern u8 en2_clip_box(i16 wx, u8 ww, i16 wy, u8 wh);
extern void en2_blit_full(void);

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
                if (e->on_ground & 2) cell = sp->aim_cell;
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
        en2_blit_full();

        s_slot_span[(u8)s] = g_en_byte_count;
        s_slot_rows[(u8)s] = g_en_row_count;
    }

    // 2. Dibuixa projectil si esta actiu:
    if (s_proj.kind && !s_proj.drawn_row_count[page])
        en2_draw_projectile(page);
}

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
        // DOS: (10 + 8) / 2 = 9 Mode 0 pixels between centres, inclusive.
        u8 x_hit = is_ball
            ? (u8)((u16)(s_proj.x - (i16)bc_a + 9) < 19)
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

extern volatile u8 g_sfx_req;

void en2_check_crate_hit(void) {
    i8 idx = en2_hit_box((i16)((i16)bc_a - 13), 19, (i16)bc_b, (i16)((i16)bc_b + 16), 1);
    bc_r = 0;
    if (idx >= 0) {
        Enemy* e = &s_enemies[(u8)idx];
        e->dead = 1;
        e->dir = ((i16)bc_c >= 0) ? 1 : -1;
        e->vy = -48; // Impuls vertical amunt 1:1 DOS yfriction=12 (6 px/frame)
        e->on_ground = 0;
        g_sfx_req = 3; // SFX_BONK (2 + 1)
        bc_r = 1;
    }
}
