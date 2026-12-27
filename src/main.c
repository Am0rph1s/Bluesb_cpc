// ============================================================
// BLUES BROTHERS CPC - Motor Genèric Resident (Bloc 0)
// ============================================================
//   - video_init(): RMR Mode 0 + CRTC + paleta (protocol GA correcte)
//   - Scroll CRTC en ring de 16 KB, amb passos horitzontals de 4 px i render
//     incremental del caràcter/fila que entra.
//   - Doble buffer per maquinari (0xC000 / 0x8000) sense flicker, amb
//     pacing VBL (objectiu 25 Hz; 14-23 fps segons la carrega real).
//   - Totes les dades específiques del nivell, ascensors, spans animats
//     (cintes + peixeres), efectes de tiles i reixes de primer pla viuen
//     al paquet del Banc 5 (src/moving_bank.c + src/level_pkg.h).
// ============================================================

#include "cpctelera.h"
#include "fdc.h"
#include "front.h"
#include "mus.h"
#ifdef PLUS_BUILD
#include "plus_rom_addrs.h"
#include "plus_asic.h"
#elif defined(DANDANATOR_BUILD)
#include "ddn_disk_tables.h"
#else
#include "disk_tables.h"
#endif
#include "sprite.h"
#include "moving.h"
#include "enemy.h"
#include "bank.h"
#include "player_frames.h"
#include "stack_canary.h"
#ifdef PLUS_BUILD
#include "plus_crt_addrs.h"
#else
#include "crt_addrs.h"
#endif

#include "level_params.h"

extern void video_init(void);
extern void render_all(u16 cam_col, u16 cam_row);
extern void render_column(u16 cam_col, u16 cam_row, u16 sx);
extern void render_row(u16 cam_col, u16 cam_row, u16 sy);
extern void render_tile_world(u8 tile_index, u16 col, u16 row,
                              u16 cam_x4, u16 cam_row);
extern void render_span_world(u16 col_row, u16 tile_cnt);
extern void hud_init(void);
extern void hud_render(u8 page, u8 force);
extern void crtc_set_display_start(u16 ma);
extern void cpc_install_isr(void);
extern volatile u8 g_ticks;

#define MAP_PTR     ((const u8*)0x4000)
#define TRIG_STRIDE 5
#define PLAY_CHARS  40
#define SUB         8
#define PH          30
#define PW          16
#define SPR_WB      8
#define SPEED_MAX   30
#define SPEED_AIR   24
#define MOVE_ACC    7
#define VY_MAX      (15 * SUB)
#define VY_MAX_UP   (21 * SUB)
#define GRAV        16
#define JUMP_VY     (-112)
#define DEAD_L      48
#define DEAD_R      88
#define DEAD_T      32
#define DEAD_B      116
#define CRATE_FLY_FRAME ((const u8*)0x7A20)

static const u8 s_crate_walk[6] = { 14, 12, 13, 15, 12, 13 };
static const u8 s_walk[6] = { 1, 2, 0, 3, 2, 0 };

#define PROFILE_BORDER 0
#if PROFILE_BORDER
static void dbg_border(u8 col) {
    __asm
        ld      bc, #0x7F10
        out     (c), c
        ld      c, a
        out     (c), c
    __endasm;
}
#else
#define dbg_border(col) ((void)0)
#endif

// Estat compartit resident (actualitzat des del mòdul de nivell al Banc 5):
u16 g_cam_x4;
u16 g_cam_row;
static u8 s_cam_ydir;
#ifdef PLUS_BUILD
u16 g_cam_x_px;
u16 g_cam_y_px;
static u16 s_plus_pl_key[2];
static u16 s_plus_carry_key[2];
static u16 s_plus_bub_key;
static u8  s_plus_sscr;
#endif

i16 s_px8, s_py8;
i16 s_vx, s_vy;
u8  s_on_ground;
u8  s_jump_prev;
u8  s_climb_prev;
u8  s_climb_t6;    // 1 = l'escala actual es una reixa (tile 6, L3)
u8  s_crouch_hold; // 1 = ajupit que continua fins poder aixecar-se (DOS unk2E==0)
u8  s_carry_kind;
u8  s_grab_prev;
u8  s_up_prev;
u8  s_down_prev;
static u8 s_drop_climb;
u8  s_in_room;
u8  s_scrolling_locked;
u8  s_carry_state;
i16 s_carry_x, s_carry_y;
i16 s_carry_vx;
u8  s_carry_drawn[2];
static u8  s_carry_drawn_span[2];
static u8  s_carry_drawn_rows[2];
static u16 s_carry_dst[2];
// Buffers de fons de caixes al Banc 7 dins del gap lliure (0x7DE0..0x7EFF):
// 64 B per pagina (0x7E00 per p=0, 0x7E40 per p=1). No col·lideix amb els frames d'en Jake!
#define CRATE_BG_PAGE(p) ((u16)(0x7E00 + ((u16)(p) << 6)))

i8  s_ground_elevator = -1;
u8  g_face;
u8  s_anim_idx, s_anim_timer;
u8  s_dazed_timer;
u8  s_dying_timer;
u8  s_invuln_timer;

static u8  s_have_drawn[2];
// M1: clau de l'ultim draw del jugador per pagina (l'omple/llegeix
// _spr_key_ops, ASM al pak C6 slot 7): k0 = x|y<<8,
// k1 = face|climb<<1|crouch<<3|carry_state<<4|on_ground<<5, k2 = carry.
// SENSE static: l'ASM del pak les resolving via bank_equ (el filtre de
// build.py no les exclou).
u16 s_spr_last_k0[2], s_spr_last_k1[2];
u8  s_spr_clean;
// M1 v3: ultim frame d'anim dibuixat per pagina (el compare d'anim el fa el
// draw site amb s_mn_cur FRESC: al check d'abans encara no s'ha seleccionat
// i seria stale — vegi enemy_table.s). Nomes el C: l'ASM no l'ha de llegir.
static u8 s_spr_last_cur[2];
// M1: el paren moving_bank_conveyor (C5) i world_flush_repaints quan escriuen
// tiles per sobre la caixa del Jake. El draw site el llegeix per decidir el
// "heal tarda" (mode 1) i el neteja. Sense static: l'ASM del C5 l'escriu via EQU.
u8  g_spr_tile_stomp;
static i8  s_pending_x, s_pending_y;

u8  s_rep_n;
u8  s_rep_col[8], s_rep_row[8], s_rep_tile[8], s_rep_pages[8];

u8 s_back_page = 1;  // M1: sense static (_spr_key_ops el llegeix via EQU)
static u8 s_complete_wait;

void main(void);

extern void render_room(u8 room_idx);
extern void palette_black(void);
extern void palette_restore(void);
extern u8 palette_table[16];

typedef struct {
    u8 src_col;
    u8 src_row;
    u8 dst_col;
    u8 dst_row;
} LevelDoor;

#ifndef PLUS_BUILD
const u16 g_crc_fdc = CRC_FDC; // stub FDC: verifica l'scratch (moving.c)
const u16 g_len_fdc = 785; // FDC.BIN sencer (sense header); ha de coincidir
                           // amb l'obj generat (si el motor creix i el CRC
                           // falla -> white-hang: actualitzar aqui)
#endif

void start(void) {
    __asm
        ld      sp, #0x3FFE
    __endasm;
    main();
}

// --- Parametres del NIVELL (runtime; venen del paquet) -------------------
// El bloc sencer del paquet (C1:0x7680) es copia aqui i s'hi accedeix
// amb les macros de level_params.h: cap constant del nivell 1 al Bloc 0
// i cap cost de codi extra per llegir-los.
LevelParams s_lv;

#ifndef PLUS_BUILD
void level_params_load(void) {
    u8 prev = bank_set(0xC1);
    cpct_memcpy(&s_lv, (const void*)0x7680, sizeof(LevelParams));
    cpct_memcpy(palette_table, (const u8*)0x7680 + sizeof(LevelParams), 16);
    bank_restore(prev);
}
#endif

// get_trig_byte, tile_type, tile_flags i is_floor_solid viuen en ASM natiu
// a engine/tile_blit.s (0 B d'IX frame).
extern u8 get_trig_byte(u16 col, u16 row, u8 offset);
extern u8 tile_type(u16 col, u16 row);
extern u8 tile_flags(u16 col, u16 row);
extern u8 is_floor_solid(u16 col, u16 row, i16 vy, u8 crouch);
#define is_ceiling_solid(col, row) is_floor_solid((col), (row), -1, 0)

static void world_flush_repaints(void) {
#ifdef PLUS_BUILD
    u8 i;
    for (i = 0; i < s_rep_n; i++) {
        render_tile_world(s_rep_tile[i], s_rep_col[i], s_rep_row[i],
                          g_cam_x4, g_cam_row);
    }
    s_rep_n = 0;
#else
    u8 i = 0;
    while (i < s_rep_n) {
        if (s_rep_pages[i] & (u8)((u8)1 << s_back_page)) {
            render_tile_world(s_rep_tile[i], s_rep_col[i], s_rep_row[i],
                              g_cam_x4, g_cam_row);
            s_rep_pages[i] &= (u8)~((u8)1 << s_back_page);
            g_spr_tile_stomp = 1;   // M1: tile repintat sobre la pagina -> el draw site fa el heal del Jake quiet
        }
        if (s_rep_pages[i] == 0) {
            s_rep_n--;
            if (i != s_rep_n) {
                s_rep_col[i] = s_rep_col[s_rep_n];
                s_rep_row[i] = s_rep_row[s_rep_n];
                s_rep_tile[i] = s_rep_tile[s_rep_n];
                s_rep_pages[i] = s_rep_pages[s_rep_n];
            }
        } else {
            i++;
        }
    }
#endif
}

static u16 camera_ma(u16 x4, u16 row) {
    return (u16)((row * 40 + x4) & 0x03FF);
}

#ifdef PLUS_BUILD
static void plus_disable_split(void) {
    g_plus_hud_split = 0;
    g_plus_pri_phase = 0;
    plus_set_pri(0);
    plus_set_split(0, 0x3000);
    plus_set_scroll(0);
    plus_spr_hide_all();
}

static void plus_wait_frame_end(void) {
    u8 t = g_ticks;
    while (g_ticks == t) { }
}

static void plus_put_c7_slot(u8 slot, const u8* src, i16 sx, i16 sy, u8 max_rows,
                             u8 flip, u8 grate, u16* key_cache, u16 new_key) {
    if (sy >= 160 || (i16)(sy + max_rows) <= 0 || sx <= -16 || sx >= 160) {
        plus_spr_hide(slot);
        return;
    }
    u8 skip = (sy < 0) ? (u8)(-sy) : 0;
    i16 y_draw = (sy < 0) ? 0 : sy;
    u8 clip = (u8)(max_rows - skip);
    if ((i16)(y_draw + clip) > 160) clip = (u8)(160 - y_draw);
    if (clip == 0) {
        plus_spr_hide(slot);
        return;
    }
    {
        u16 k = (u16)((new_key & 0x3Fu) | ((u16)flip << 6) |
                      ((u16)(skip & 0x0Fu) << 7) | ((u16)((clip - 1) & 0x0Fu) << 11));
        if (*key_cache != k || grate) {
            *key_cache = grate ? 0xFFFFu : k;
            g_plus_spr_slot = slot;
            g_plus_spr_flip = flip;
            g_plus_spr_clip = clip;
            g_plus_spr_grate = grate;
            if (g_plus_spr_expanded) {
                plus_spr_upload_exp(src + ((u16)skip << 4));
            } else {
                plus_spr_upload(src + ((u16)skip << 3));
            }
        }
    }
    g_plus_spr_x = (i16)((sx << 2) + PLUS_SPR_X_OFF);
    g_plus_spr_y = (i16)(y_draw + PLUS_SPR_Y_OFF);
    g_plus_spr_mag = PLUS_SPR_MAG_M0;
    plus_spr_apply(slot);
}
#endif

static void repaint_both_buffers(void) {
#ifdef PLUS_BUILD
    plus_disable_split();
    s_plus_pl_key[0] = s_plus_pl_key[1] = 0xFFFFu;
    s_plus_carry_key[0] = s_plus_carry_key[1] = 0xFFFFu;
    s_plus_bub_key = 0xFFFFu;
    s_plus_sscr = s_in_room ? 0u : 0x80u;
    g_cam_x_px = (u16)(g_cam_x4 << 2);
    g_cam_y_px = (u16)(g_cam_row << 3);
    g_vram_start = camera_ma(g_cam_x4, g_cam_row);
    s_cam_ydir = 0;
    s_pending_x = 0;
    s_pending_y = 0;
    g_popup_timer = 0;
    g_popup_drawn[0] = 0;
    g_popup_drawn[1] = 0;
    s_page_conveyor_phase[0] = (u8)(s_conveyor_phase + 0x80);
    g_vram_base_hi = 0x80;
    s_back_page = 0;
    if (s_in_room) {
        render_room(0);
    } else {
        render_all(g_cam_x4, g_cam_row);
    }
    hud_render(0, 1);
    crtc_set_display_start((u16)(0x2000u + g_vram_start));
    cpc_wait_vsync_start();
    plus_set_scroll(s_plus_sscr);
    plus_set_split(159, 0x3000u);
    g_plus_pri_phase = 0;
    plus_set_pri(158);
    g_plus_hud_split = 1;
#else
    u8 p;
    g_vram_start = camera_ma(g_cam_x4, g_cam_row);
    s_cam_ydir = 0;
    s_pending_x = 0;
    s_pending_y = 0;
    g_popup_timer = 0;
    g_popup_drawn[0] = 0;
    g_popup_drawn[1] = 0;
    s_page_conveyor_phase[0] = (u8)(s_conveyor_phase + 0x80);
    s_page_conveyor_phase[1] = (u8)(s_conveyor_phase + 0x80);
    for (p = 0; p < 2; p++) {
        g_vram_base_hi = p ? 0x80 : 0xC0;
        if (s_in_room) render_room(0);
        else render_all(g_cam_x4, g_cam_row);
        hud_render(p, 1);
    }
    crtc_set_display_start((u16)(0x3000 + g_vram_start));
    s_back_page = 1;
#endif
}

static void enter_door(u8 dst_col, u8 dst_row) {
#ifdef PLUS_BUILD
    plus_disable_split();
#endif
    palette_black();

    // 1:1 DOS: convert dst tile to CPC coordinates
    s_px8 = (i16)(((u16)dst_col << 6) - 32);
    s_py8 = (i16)(((u16)(dst_row + 1) << 7) - 240);
    s_vx = 0;
    s_vy = 0;
    s_on_ground = 1;
    s_dazed_timer = 0;
    s_dying_timer = 0;
    s_jump_prev = 0;

    if (dst_row >= s_lv.room_row0) {
        // Entering Room (sense __divuchar ni __mulint)
        u8 base_col = 0;
        while ((u8)(base_col + s_lv.room_cols) <= dst_col) {
            base_col += s_lv.room_cols;
        }
        s_in_room = 1;
        s_scrolling_locked = 1;
        g_cam_x4 = (u16)base_col << 1;
        g_cam_row = s_lv.room_cam_row;
        enemy_room_exit(0, 0);
    } else {
        // Exiting Room to main level
        i16 cam_col = (i16)dst_col - 10;
        i16 cam_r = (i16)dst_row - 6;
        s_in_room = 0;
        s_scrolling_locked = 0;

        if (cam_col < 0) cam_col = 0;
        if (cam_col > (i16)(s_lv.map_w - 20)) cam_col = (i16)(s_lv.map_w - 20);
        g_cam_x4 = (u16)(cam_col << 1);

        if (cam_r < 0) cam_r = 0;
        if (cam_r > (i16)(s_lv.max_cam_row >> 1)) cam_r = (i16)(s_lv.max_cam_row >> 1);
        g_cam_row = (u16)(cam_r << 1);
        enemy_room_exit((i16)(s_px8 >> 3), (i16)(s_py8 >> 3));
    }
    s_have_drawn[0] = 0;
    s_have_drawn[1] = 0;
    s_carry_drawn[0] = 0;
    s_carry_drawn[1] = 0;
    s_rep_n = 0;

    repaint_both_buffers();
    if (!s_in_room) {
        moving_draw(0, g_cam_x4, g_cam_row);
#ifndef PLUS_BUILD
        moving_draw(1, g_cam_x4, g_cam_row);
#endif
    }

    palette_restore();
}

static void check_doors(void) {
    u8 j_col = (u8)(((s_px8 >> 3) + 8) >> 3);
    // s_py8 es el top; la taula de portes del DOS indexa la fila de
    // l'ultim pixel dels peus (top + PH - 1), no la base exclusiva.
    u8 j_row = (u8)(((s_py8 >> 3) + PH - 1) >> 4);
    u8 i, prev;
    const LevelDoor* d;
#ifdef PLUS_BUILD
    prev = bank_set(g_rom_bank5_slot);
#else
    prev = bank_set(0xC1);
#endif
    d = (const LevelDoor*)(u16)s_lv.doors_off;
    for (i = 0; i < s_lv.door_count; i++, d++) {
        if (d->src_col == j_col && d->src_row == j_row) {
            u8 dc = d->dst_col;
            u8 dr = d->dst_row;
            bank_restore(prev);
            enter_door(dc, dr);
#ifdef PLUS_BUILD
            plus_sfx_play(SFX_DOOR);
#endif
            return;
        }
    }
    bank_restore(prev);
}



#ifndef PLUS_BUILD
static void sync_backbuffer(i8 dx, i8 dy, u16 target_x4, u16 target_row) {
    if (dx > 0) {
        if (dx > 1) render_column(target_x4, target_row, 38);
        render_column(target_x4, target_row, 39);
    } else if (dx < 0) {
        render_column(target_x4, target_row, 0);
        if (dx < -1) render_column(target_x4, target_row, 1);
    }

    // La camera pot fer 2 files per frame (16 px, el ritme de la caiguda
    // maxima) i el backbuffer nomes te 2 frames de retard: cal repintar
    // fins a 4 files noves.
    if (dy > 0) {
        u8 i;
        for (i = 0; i < (u8)dy && i < 4; i++) render_row(target_x4, target_row, (u8)(19 - i));
    } else if (dy < 0) {
        u8 i;
        for (i = 0; i < (u8)(-dy) && i < 4; i++) render_row(target_x4, target_row, i);
    }
}
#endif

#ifndef PLUS_BUILD
static void carry_restore(u8 page) __naked {
    (void)page;
    __asm
        ld   e, a                   ;; E = page (0 or 1)
        ld   d, #0
        ld   hl, #_s_carry_drawn
        add  hl, de
        ld   a, (hl)
        or   a
        ret  z
        ld   (hl), #0
        ld   hl, #_s_carry_dst
        add  hl, de
        add  hl, de
        ld   c, (hl)
        inc  hl
        ld   b, (hl)
        ld   (_g_moving_dst), bc
        ld   hl, #0x7E00
        bit  0, e
        jr   z, cr_bg$
        ld   hl, #0x7E40
    cr_bg$:
        ld   (_g_moving_background), hl
        ld   hl, #_s_carry_drawn_span
        add  hl, de
        ld   a, (hl)
        ld   (_g_moving_span), a
        ld   hl, #_s_carry_drawn_rows
        add  hl, de
        ld   a, (hl)
        ld   (_g_moving_rows), a
        ld   a, #0xC7
        call _bank_set
        push af
        call _moving_restore_box
        pop  af
        jp   _bank_restore
    __endasm;
}

static u8 s_cd_page;

static void carry_draw(u8 page) __naked {
    (void)page;
    __asm
        ld   (_s_cd_page), a
        ld   a, (_s_carry_kind)
        dec  a
        ret  nz

        ld   a, (_s_carry_state)
        or   a
        jr   nz, cd_thrown$
        ld   a, (_s_invuln_timer)
        bit  1, a
        ret  nz
        ld   hl, (_s_px8)
        sra  h
        rr   l
        sra  h
        rr   l
        sra  h
        rr   l
        ld   de, #4
        add  hl, de
        res  0, l
        push hl                     ;; (SP) = cx
        ld   hl, (_s_py8)
        sra  h
        rr   l
        sra  h
        rr   l
        sra  h
        rr   l
        ld   de, #-15
        add  hl, de                 ;; HL = cy
        jr   cd_coords_ok$

    cd_thrown$:
        ld   hl, (_s_carry_x)
        sra  h
        rr   l
        sra  h
        rr   l
        sra  h
        rr   l
        res  0, l
        push hl                     ;; (SP) = cx
        ld   hl, (_s_carry_y)
        sra  h
        rr   l
        sra  h
        rr   l
        sra  h
        rr   l                      ;; HL = cy

    cd_coords_ok$:
        ;; Y clipping: view_y = g_cam_row << 3
        ex   de, hl                 ;; DE = cy
        ld   hl, (_g_cam_row)
        add  hl, hl
        add  hl, hl
        add  hl, hl                 ;; HL = view_y
        ld   b, h
        ld   c, l                   ;; BC = view_y
        ld   h, d
        ld   l, e                   ;; HL = cy
        or   a
        sbc  hl, bc                 ;; HL = dy = cy - view_y
        push hl                     ;; save dy
        ld   de, #15
        add  hl, de
        ld   de, #175
        or   a
        sbc  hl, de
        pop  hl                     ;; HL = dy
        jr   c, cd_y_vis$
        pop  hl                     ;; discard cx
        ret

    cd_y_vis$:
        bit  7, h
        jr   z, cd_y_nonneg$
        xor  a
        sub  l
        ld   d, a                   ;; D = start_row
        ld   a, #16
        add  a, l
        ld   e, a                   ;; E = row_count
        push bc                     ;; stack: cx, clip_y0
        jr   cd_y_done$

    cd_y_nonneg$:
        push hl
        add  hl, bc                 ;; HL = clip_y0
        ex   (sp), hl               ;; HL = dy, (SP) = clip_y0
        ld   d, #0                  ;; D = start_row = 0
        ld   a, l
        cp   #145
        jr   c, cd_y_full$
        ld   a, #160
        sub  l
        ld   e, a                   ;; E = 160 - dy
        jr   cd_y_done$
    cd_y_full$:
        ld   e, #16                 ;; E = row_count = 16

    cd_y_done$:
        ;; stack: cx, clip_y0; D = start_row, E = row_count
        pop  bc                     ;; BC = clip_y0
        pop  hl                     ;; HL = cx
        push de                     ;; stack: row_pair
        push bc                     ;; stack: row_pair, clip_y0
        push hl                     ;; stack: row_pair, clip_y0, cx

        ;; X clipping: view_x = g_cam_x4 << 2
        ld   de, (_g_cam_x4)
        ex   de, hl
        add  hl, hl
        add  hl, hl                 ;; HL = view_x
        ld   b, h
        ld   c, l                   ;; BC = view_x
        pop  hl                     ;; HL = cx
        push hl                     ;; stack: row_pair, clip_y0, cx
        or   a
        sbc  hl, bc                 ;; HL = dx = cx - view_x
        push hl
        ld   de, #7
        add  hl, de
        ld   de, #167
        or   a
        sbc  hl, de
        pop  hl                     ;; HL = dx
        jr   c, cd_x_vis$
        pop  hl
        pop  hl
        pop  hl
        ret

    cd_x_vis$:
        bit  7, h
        jr   z, cd_x_nonneg$
        xor  a
        sub  l
        srl  a
        ld   h, a                   ;; H = start_byte
        ld   a, #4
        sub  h
        ld   l, a                   ;; L = byte_count
        pop  de                     ;; discard cx
        ld   d, b
        ld   e, c                   ;; DE = clip_x0 = view_x
        jr   cd_x_done$

    cd_x_nonneg$:
        ld   a, l
        cp   #154
        jr   c, cd_x_full$
        ld   a, #160
        sub  l
        srl  a
        ld   l, a                   ;; L = byte_count
        jr   cd_x_set$
    cd_x_full$:
        ld   l, #4
    cd_x_set$:
        ld   h, #0                  ;; H = start_byte = 0
        pop  de                     ;; DE = clip_x0 = cx

    cd_x_done$:
        ld   a, l
        or   a
        jr   nz, cd_x_nz$
        pop  bc
        pop  hl
        ret
    cd_x_nz$:
        ;; stack: row_pair, clip_y0; DE = clip_x0, H = start_byte, L = byte_count
        pop  bc                     ;; BC = clip_y0
        ex   (sp), hl               ;; (SP) = H:start_byte, L:byte_count; HL = row_pair
        push hl                     ;; stack: byte_pair, row_pair

        push bc                     ;; arg y = clip_y0
        ld   a, (_s_cd_page)
        call _ring_address          ;; DE = dst
        ld   (_g_moving_dst), de

        ld   a, (_s_cd_page)
        ld   c, a
        ld   b, #0
        ld   hl, #_s_carry_dst
        add  hl, bc
        add  hl, bc
        ld   (hl), e
        inc  hl
        ld   (hl), d

        ld   hl, #_s_carry_drawn
        add  hl, bc
        ld   (hl), #1

        ld   hl, #0x7E00
        bit  0, c
        jr   z, cd_bg_ok$
        ld   hl, #0x7E40
    cd_bg_ok$:
        ld   (_g_moving_background), hl

        pop  bc                     ;; B = start_row, C = row_count
        pop  de                     ;; D = start_byte, E = byte_count
        push bc                     ;; save start_row/row_count
        push de                     ;; save start_byte/byte_count

        ld   a, (_s_cd_page)
        ld   c, a
        ld   b, #0
        ld   hl, #_s_carry_drawn_span
        add  hl, bc
        ld   (hl), e
        ld   a, e
        ld   (_g_moving_span), a

        pop  de                     ;; D = start_byte, E = byte_count
        pop  bc                     ;; B = start_row, C = row_count
        push bc
        push de
        ld   a, (_s_cd_page)
        ld   e, a
        ld   d, #0
        ld   hl, #_s_carry_drawn_rows
        add  hl, de
        ld   (hl), c
        ld   a, c
        ld   (_g_moving_rows), a

        pop  de                     ;; D = start_byte, E = byte_count
        pop  bc                     ;; B = start_row, C = row_count

        ld   a, e
        add  a, a
        ld   c, a
        ld   a, #8
        sub  c
        ld   (_g_moving_spr_skip), a

        ;; sprite = 0x7A20 + (start_row << 3) + (start_byte << 1)
        ld   l, b
        ld   h, #0
        add  hl, hl
        add  hl, hl
        add  hl, hl
        sla  d
        ld   e, d
        ld   d, #0
        add  hl, de
        ld   de, #0x7A20
        add  hl, de
        ld   (_g_moving_sprite), hl

        ld   a, #0xC7
        call _bank_set
        push af
        call _moving_blit_box
        pop  af
        call _bank_restore
        ld   a, (_s_carry_state)
        or   a
        ret  nz
        .globl _sprite_grate_box
        jp   _sprite_grate_box
    __endasm;
}
#endif

void carry_abort(void) {
    s_carry_kind = 0;
    s_carry_state = 0;
    // NO sprite_abort_balloon(): si nomes neteja els flags, el globus/
    // paraigües queda dibuixat a pantalla (el restore del frame seguent
    // ja el borra amb el fons correcte).
}

// 1:1 DOS tiles.c:907-919 + level.c:1583-1593 (kind=10, b6=2/3/4): l'àcid
// sempre fa mal (-1 cor, invuln 75, rebot). Cos a hud_bank.c (C1 compartit,
// amb marge); aquí només el wrapper (el resident també va just).
extern void acid_hurt_o(void);
extern void game_pause_o(void);
void acid_hurt(i16 vy) {
    bc_a = (u16)vy;
#ifdef PLUS_BUILD
    call_banked(ROM_SLOT_MUS0, (void*)acid_hurt_o);
#else
    call_banked(0xC0, (void*)acid_hurt_o);
#endif
}

static u8 anim_step(u8 speed, u8 max_idx) {
    if (s_anim_idx >= max_idx) s_anim_idx = 0;
    s_anim_timer++;
    if (s_anim_timer >= speed) {
        s_anim_timer = 0;
        s_anim_idx++;
        if (s_anim_idx >= max_idx) s_anim_idx = 0;
    }
    return s_anim_idx;
}

static u8 select_player_anim(u8 climbing, i8 move, u8 jump, u8 crouch, i16 bsy) {
    if (s_dying_timer) {
        if (s_vy != 0 && !s_on_ground) return 4;
        return (s_dying_timer & 8) ? 10 : 11;
    }
    if (s_dazed_timer) {
        // Frames 26, 27, 28 (dazed1, dazed2, dazed3): estrelletes autèntiques DOS girant sobre el cap!
        u8 f = (u8)(s_dazed_timer >> 2);
        while (f >= 3) f -= 3;
        return (u8)(26 + f);
    }
    if (s_dance_timer) {
        return (s_dance_timer & 8) ? 10 : 11;
    }
    if (climbing == 1) {
        if (jump || crouch || move != 0) {
            return anim_step(2, 2) ? 5 : 9;
        }
        s_anim_timer = 0;
        return 5;
    }
    if (climbing == 2) {
        if (move != 0) {
            return (u8)(21 + anim_step(3, 3));
        }
        if (jump || crouch) {
            return anim_step(3, 2) ? 24 : 21;
        }
        s_anim_timer = 0;
        return s_on_ground ? 25 : 21;
    }
    if (climbing == 4) {
        return (u8)(17 + anim_step(2, 3));
    }
    if (s_carry_kind == 2 && !s_carry_state) {
        return 20;
    }
    if (s_carry_kind == 8) {
        if (!s_on_ground) return 20; // Planejar amb paraigües a l'aire (sempre frame 20)
        if (move != 0) {
            return s_crate_walk[anim_step(2, 4)];
        }
        s_anim_timer = 0;
        return 13; // Peus ferms a terra agafant el paraigües
    }
    if (s_carry_kind == 1 && !s_carry_state) {
        if (!s_on_ground) return 16;
        if (move != 0) {
            return s_crate_walk[anim_step(2, 6)];
        }
        s_anim_idx = 0;
        s_anim_timer = 0;
        // 1:1 DOS: repòs amb caixa/paraigües = animframes_ptr[44/4] =
        // animframe_00c7 = [5, 14,14,14,14,14] (SQV 14 -> cel·la 13).
        return 13;
    }
    if (!s_on_ground || (u16)(bsy + 30) > 160) {
        return 4;
    }
    if (crouch || s_crouch_hold) {
        if (move != 0) {
            return (u8)(7 + anim_step(3, 2));
        }
        s_anim_timer = 0;
        return 6;
    }
    if (move != 0) {
        return s_walk[anim_step(2, 6)];
    }
    s_anim_idx = 0;
    s_anim_timer = 0;
    return 0;
}

static i16 s_ps_px, s_ps_py, s_ps_evx, s_ps_prev_feet, s_ps_curr_feet, s_ps_elev_top;
static u16 s_ps_prev_head, s_ps_c_mid1, s_ps_c_mid2, s_ps_feet_row, s_ps_head_row, s_ps_top_row, s_ps_col;
static u8  s_ps_climbing, s_ps_jump, s_ps_crouch, s_ps_drop, s_ps_landed;

#ifdef PLUS_BUILD
// BC = màscara de paret (C) i desplaçament lateral (B).
// DE conserva la fila entre consultes. La pila guarda la X candidata.
static void plus_move_x(void) __naked {
    __asm
        ld hl,(_s_ps_evx)
        ld a,h
        or l
        ret z
        ld bc,#0x0b01
        bit 7,h
        jr z,px_right
        ld bc,#0x0402
px_right:
        ld de,(_s_px8)
        add hl,de
        push hl
        sra h
        rr l
        sra h
        rr l
        sra h
        rr l
        ld e,b
        ld d,#0
        add hl,de
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld (_s_ps_col),hl

        ld de,(_s_ps_py)
        ld a,e
        and #15
        ld b,a
        sra d
        rr e
        sra d
        rr e
        sra d
        rr e
        sra d
        rr e
        inc de
        // Peus i cap coincideixen quan (py & 15) < 3.
        cp #3
        jr c,px_feet
        inc de
px_feet:
        call px_test
        jr nz,px_hit
        ld a,(_s_ps_climbing)
        cp #2
        jr z,px_head
        ld a,(_s_ps_crouch)
        or a
        jr nz,px_move
px_head:
        ld a,b
        cp #3
        jr c,px_top
        dec de
        ld hl,(_s_ps_col)
        call px_test
        jr nz,px_hit
px_top:
        ld a,(_s_ps_climbing)
        cp #2
        jr z,px_move
        cp #4
        jr z,px_move
        dec de
        ld hl,(_s_ps_col)
        call px_test
        jr nz,px_hit
px_move:
        pop hl
        ld (_s_px8),hl
        ret
px_hit:
        pop hl
        ld hl,#0
        ld (_s_vx),hl
        ret
px_test:
        push bc
        push de
        call _tile_flags
        pop de
        pop bc
        and c
        ret
    __endasm;
}
#endif

static void player_physics_step(i16 belt_push, u8 climbing, u8 jump, u8 crouch) {
    s_ps_climbing = climbing;
    s_ps_jump = jump;
    s_ps_crouch = crouch;
    s_ps_px = (i16)(s_px8 >> 3);
    s_ps_py = (i16)(s_py8 >> 3);
    s_ps_evx = (i16)(s_vx + belt_push);

    if (s_carry_kind == 1 && s_carry_state) {
        i16 cx, cy, sx, sy;
        cx = (i16)(s_carry_x >> 3);
        cy = (i16)(s_carry_y >> 3);
        sx = (i16)((cx - (i16)(g_cam_x4 * 4)) >> 1);
        sy = (i16)(cy - (i16)(g_cam_row * 8));
        s_carry_x = (i16)(s_carry_x + s_carry_vx);
        if (sx < -4 || sx > 84 || sy < -16 || sy > 160 || cx < 8 || cx > (i16)(s_lv.map_w_px - 8)) {
            carry_abort();
        } else if (enemy_check_crate_hit(cx, cy, s_carry_vx)) {
#ifdef PLUS_BUILD
            plus_sfx_play(SFX_HURT);
#endif
            carry_abort();
        }
    }

    // --- Moviment horitzontal i col·lisió de parets ---
#ifdef PLUS_BUILD
    plus_move_x();
#else
    {
        s_ps_feet_row = (u16)((s_ps_py + 29) >> 4);
        s_ps_head_row = (u16)((s_ps_py + 16) >> 4);
        s_ps_top_row  = (u16)(s_ps_py >> 4);
        if (s_ps_evx > 0) {
            u16 next_px = (u16)((s_px8 + s_ps_evx) >> 3);
            u8 fl;
            s_ps_col = (u16)((next_px + 11) >> 3);
            fl = tile_flags(s_ps_col, s_ps_feet_row);
            if (!s_ps_crouch || s_ps_climbing == 2) {
                if (s_ps_head_row != s_ps_feet_row) fl |= tile_flags(s_ps_col, s_ps_head_row);
                if (!s_ps_crouch && s_ps_climbing != 4 && s_ps_climbing != 2) fl |= tile_flags(s_ps_col, s_ps_top_row);
            }
            if (fl & 1) {
                s_vx = 0;
            } else {
                s_px8 = (i16)(s_px8 + s_ps_evx);
            }
        } else if (s_ps_evx < 0) {
            u16 next_px = (u16)((s_px8 + s_ps_evx) >> 3);
            u8 fl;
            s_ps_col = (u16)((next_px + 4) >> 3);
            fl = tile_flags(s_ps_col, s_ps_feet_row);
            if (!s_ps_crouch || s_ps_climbing == 2) {
                if (s_ps_head_row != s_ps_feet_row) fl |= tile_flags(s_ps_col, s_ps_head_row);
                if (!s_ps_crouch && s_ps_climbing != 4 && s_ps_climbing != 2) fl |= tile_flags(s_ps_col, s_ps_top_row);
            }
            if (fl & 2) {
                s_vx = 0;
            } else {
                s_px8 = (i16)(s_px8 + s_ps_evx);
            }
        }
    }
#endif
    {
        i16 min_x = s_in_room ? (i16)(g_cam_x4 << 5) : 0;
        i16 max_x = s_in_room ? (i16)(min_x + 1152) : (i16)((s_lv.map_w_px - PW) * SUB);
        if (s_px8 < min_x) { s_px8 = min_x; s_vx = 0; }
        else if (s_px8 > max_x) { s_px8 = max_x; s_vx = 0; }
    }
    s_ps_px = (i16)(s_px8 >> 3);

    // --- Moviment vertical i gravetat ---
    {
        s_ps_prev_feet = (i16)(s_ps_py + PH);
        s_ps_prev_head = (s_ps_py >= 3) ? (u16)(((s_ps_py + 29) >> 4) - 2) : 0;
        if (!s_ps_climbing) {
            if (s_carry_kind == 2 && !s_carry_state) {
                s_vy = -8;
                s_on_ground = 0;
                s_ground_elevator = -1;
            } else {
                if (!s_on_ground) {
                    s_vy = (i16)(s_vy + GRAV);
                    if (s_vy > VY_MAX) s_vy = VY_MAX;
                    if (s_vy < -VY_MAX_UP) s_vy = -VY_MAX_UP;
                } else {
                    s_vy = 0;
                }
                if (s_ps_jump && !s_jump_prev && s_on_ground) {
                    u8 di = 0, si = 0;
                    if (!s_ps_crouch && s_ps_climbing != 2 && !s_invuln_timer) {
                        s_ps_col = (u16)((s_ps_px + 5) >> 3);
                        s_ps_feet_row = (u16)((s_ps_py + 29) >> 4);
                        di = (s_ps_feet_row >= 2) ? tile_type(s_ps_col, (u16)(s_ps_feet_row - 2)) : 0;
                        si = tile_type(s_ps_col, s_ps_feet_row);
                    }
                    if (di == 10 && (si == 0 || si == 1)) {
                        s_dazed_timer = 24;
                        s_vy = 0;
                        s_vx = 0;
                        if (s_carry_kind == 1 && !s_carry_state) carry_abort();
#ifdef PLUS_BUILD
                        plus_sfx_play(SFX_BONK);
#endif
                    } else {
                        s_vy = (s_carry_kind == 1 && !s_carry_state) ? -72 : JUMP_VY;
                        s_on_ground = 0;
                        s_ground_elevator = -1;
#ifdef PLUS_BUILD
                        plus_sfx_play(SFX_JUMP);
#endif
                    }
                }
                if (s_carry_kind == 8 && s_vy > 8) s_vy = 8;
            }
        }
        s_jump_prev = s_ps_jump;

        s_py8 = (i16)(s_py8 + s_vy);
        s_ps_py = (i16)(s_py8 >> 3);

        {
            s_ps_curr_feet = (i16)(s_ps_py + PH);
            s_ps_c_mid1 = (u16)((s_ps_px + 5) >> 3);
            s_ps_c_mid2 = (u16)((s_ps_px + 8) >> 3);
            s_ps_landed = 0;

            if (s_vy >= 0 && g_on_ice != 2) {
                if (s_ps_climbing != 1) {
                    i8 elevator_id;
                    bc_a = (u16)s_ps_px; bc_b = (u16)s_ps_prev_feet; bc_c = (u16)s_ps_curr_feet;
                    bc_d = (u16)s_vy; bc_e = (u16)&s_ps_elev_top;
                    elevator_id = moving_find_landing();
                    if (elevator_id >= 0) {
                        s_ps_py = s_ps_elev_top;
                        s_py8 = (i16)(s_ps_py * SUB);
                        s_vy = 0;
                        s_on_ground = 1;
                        s_ground_elevator = elevator_id;
                        s_ps_landed = 1;
                        s_drop_climb = 0;
                    }
                }
                {
                    u16 max_r = s_in_room ? (u16)(s_lv.room_row0 + s_lv.room_rows) : s_lv.map_h;
                    s_ps_feet_row = (u16)(s_ps_curr_feet >> 4);
                    if (!s_ps_landed && s_ps_feet_row < max_r) {
                        i16 surf = (i16)(s_ps_feet_row << 4);
                        if (s_ps_prev_feet <= surf && s_ps_curr_feet >= surf) {
                            u8 s = is_floor_solid(s_ps_c_mid1, s_ps_feet_row, s_vy, s_ps_drop);
                            if (s_ps_climbing != 4 && s_ps_c_mid2 != s_ps_c_mid1) {
                                s = (u8)((s & 3) | is_floor_solid(s_ps_c_mid2, s_ps_feet_row, s_vy, s_ps_drop));
                            }
                            if (s_ps_climbing == 1) s &= 3;
                            if (s) {
                                s_ps_py = (i16)(surf - PH);
                                s_py8 = (i16)(s_ps_py * SUB);
                                if (s & 2) {
                                    s_vy = (i16)(-(s_vy + (6 * SUB)));
                                    if (s_vy < -VY_MAX_UP) s_vy = -VY_MAX_UP;
                                    s_on_ground = 0;
#ifdef PLUS_BUILD
                                    plus_sfx_play(SFX_SPRING);
#endif
                                } else {
                                    s_vy = 0;
                                    s_on_ground = 1;
                                }
                                s_ground_elevator = -1;
                                s_ps_landed = 1;
                                s_drop_climb = 0;
                                if (s_ps_climbing == 1) s_climb_prev = 0;
                            } else if (s_ps_drop && s_ps_curr_feet == surf) {
                                s_py8 = (i16)((surf - PH + 1) * SUB);
                            }
                        }
                    }
                }
                if (!s_ps_landed) {
                    s_on_ground = 0;
                    s_ground_elevator = -1;
                }
            } else if (s_vy < 0) {
                u8 hit = 0;
                s_drop_climb = 0;
                u16 r = s_ps_prev_head;
                u8 n = 0;
                s_ps_head_row = (s_ps_py >= 3) ? (u16)(((s_ps_py + 29) >> 4) - 2) : 0;
                while (r >= s_ps_head_row && n < 4) {
                    if (is_ceiling_solid(s_ps_c_mid1, r) ||
                        (s_ps_c_mid2 != s_ps_c_mid1 && is_ceiling_solid(s_ps_c_mid2, r))) {
                        s_ps_head_row = r;
                        hit = 1;
                        break;
                    }
                    if (r == 0) break;
                    r--; n++;
                }
                if (hit || is_ceiling_solid(s_ps_c_mid1, s_ps_head_row) ||
                    (s_ps_c_mid2 != s_ps_c_mid1 && is_ceiling_solid(s_ps_c_mid2, s_ps_head_row))) {
                    i16 snap_py = (i16)(((s_ps_head_row + 1) << 4) + 2);
                    i16 prev_py = (i16)(s_ps_prev_feet - PH);
                    s_ps_py = (snap_py > prev_py) ? prev_py : snap_py;
                    s_py8 = (i16)(s_ps_py * SUB);
                    s_vy = 0;
                }
                s_on_ground = 0;
                s_ground_elevator = -1;
            }
        }
    }
}

extern void zx0_decompress(const void* src, void* dst);

volatile u8 g_player_choice; // 0=Jake, 1=Elwood (l'escriu el FRONT al
                    // select via EQU; el loop la llegeix)
volatile u8 g_map_level; // 0..5 (el GAME l'escriu abans del mapa; el FRONT
                    // hi pinta sticker nota + ruta statica DOS via EQU)
static u8 g_front_map_only; // 1 = tornar al FRONT per la transicio de mapa
// 1:1 DOS (level.c init_level): en completar un nivell es conserven vides,
// cors i discos (nomes es reinicien a l'entrada del nivell 0 o en morir);
// l'instrument si que es reinicia (data5F = 0).
static u8 g_keep_counters; // 1 = la propera carrega conserva comptadors
u8 g_mus_ready = 0; // 1 = player iniciat (la ISR pot sonar). 0 fins al
                    // primer mus_init: evita Play sobre C1 buit (reboot).

#ifdef PLUS_BUILD

static void load_level_packages(void) {
    static const u8 lvl_mus_slot[6] = {
        ROM_SLOT_MUS0, ROM_SLOT_MUS0, ROM_SLOT_MUS1,
        ROM_SLOT_MUS0, ROM_SLOT_MUS0, ROM_SLOT_MUS1
    };
    static const u16 lvl_song_addr[6] = {
        PLUS_SONG_MAIN_ADDR, PLUS_SONG_THEME1_ADDR, PLUS_SONG_THEME2_ADDR,
        PLUS_SONG_MAIN_ADDR, PLUS_SONG_THEME1_ADDR, PLUS_SONG_THEME2_ADDR
    };
    u8 lvl = g_map_level;
    u8 prev;
    if (lvl >= 6) lvl = 5;
    g_rom_tiles_slot = (u8)(ROM_SLOT_TILES_BASE + lvl);
    g_rom_enemi_slot = (u8)(ROM_SLOT_ENEMI_BASE + lvl);
    g_rom_bank5_slot = (u8)(ROM_SLOT_BANK5_BASE + lvl);
    g_rom_mus_slot = lvl_mus_slot[lvl];
    g_rom_song_addr = lvl_song_addr[lvl];

    prev = bank_set(g_rom_bank5_slot);
    cpct_memcpy(&s_lv, (const void*)0xE000u, sizeof(LevelParams));
    cpct_memcpy(g_plus_bg_pal12, (const void*)0xE0A0u, 32);
    cpct_memcpy(g_plus_spr_pal12, (const void*)0xE0C0u, 30);
    zx0_decompress((const void*)0xE600u, (void*)0x4000u);
    zx0_decompress((const void*)(*(const u16*)0xE0E0u), (void*)(u16)s_lv.rooms_off);
    bank_restore(prev);

    video_init();
}

static void restore_level_tiles(void) {
    u8 prev = bank_set(g_rom_bank5_slot);
    const u8* e = (const u8*)0xE180u;
    u16 n = *(const u16*)e;
    e += 2;
    while (n--) {
        u8 col = e[0];
        u8 row = e[1];
        u8 tile = e[2];
        e += 3;
        ((u8*)0x4000u)[((u16)row << 7) + col] = tile;
    }

    e = (const u8*)(u16)s_lv.restore_off;
    n = *(const u16*)e;
    e += 2;
    while (n--) {
        u16 off = *(const u16*)e;
        u8 tile = e[2];
        e += 3;
        ((u8*)(u16)s_lv.rooms_off)[off] = tile;
    }
    bank_restore(prev);
}

extern void gameover_o(void);
static void draw_gameover_banner(u8 page) {
    u8 prev = bank_set(g_rom_enemi_slot);
    cpct_memcpy((void*)0x7800u, (const void*)0xFA00u, 1360);
    bank_restore(prev);
    bc_a = page;
    call_banked(ROM_SLOT_MUS0, (void*)gameover_o);
}

#else
// ============================================================
// Carregador generic de paquets de nivell (docs/LEVEL_PACKAGE.md)
// ------------------------------------------------------------
// Capcalera (16 B): magic 'B', version, level_id, flags, total_len,
//   n_sections, disc_id, hdr_crc, reserved.
// Seccio (8 B): bank, flags (bit0=ZX0), dest(u16), src_off(u16), src_len(u16).
// Retorna 1 si el fitxer s'ha llegit, el CRC es correcte i el manifest es valid.
// ============================================================
static u8  s_last_package_flags;
static u16 s_lp_dst, s_lp_off, s_lp_len;
static u8  s_lp_i, s_lp_prev;
static const u8* s_lp_d;

static u8 load_package(const DiskFileDesc* f, u16 crc) {
    const u8* pak = (const u8*)0x8320;
    u8 tries;
    // El parser corre al resident: el scratch fix continua visible quan es
    // commuten els bancs de destinacio. El FDC nomes fa la lectura fisica.
    s_last_package_flags = 0;
    for (tries = 0; tries < 3; ++tries) {
        if (fdc_load_file(0xC0, f, 0xC0, (void*)pak) &&
            fdc_crc16(pak, (u16)(f->ondisk_bytes - 128)) == crc) break;
    }
    if (tries == 3) return 0;
    if (pak[0] != 0x42 || pak[1] != 1) return 0;
    s_last_package_flags = pak[3];
    for (s_lp_i = 0; s_lp_i < pak[6]; s_lp_i++) {
        s_lp_d = pak + 16 + (u16)s_lp_i * 8;
        s_lp_dst = (u16)(s_lp_d[2] | ((u16)s_lp_d[3] << 8));
        s_lp_off = (u16)(s_lp_d[4] | ((u16)s_lp_d[5] << 8));
        s_lp_len = (u16)(s_lp_d[6] | ((u16)s_lp_d[7] << 8));
        s_lp_prev = bank_set(s_lp_d[0]);
        if (s_lp_d[1] & 1) zx0_decompress(pak + s_lp_off, (void*)s_lp_dst);
        else cpct_memcpy((void*)s_lp_dst, pak + s_lp_off, s_lp_len);
        bank_restore(s_lp_prev);
    }
    return 1;
}


// ============================================================
// Carrega del nivell des del disc + reset de video.
// 1:1 DOS: el bucle principal de game.c crida load_level_data(g_vars.level)
// a CADA iteracio del bucle de nivell (game.c:344), o sigui tambe despres
// de morir. Aixo es el que fa que discos, cors, ulleres i interrogants
// tornin a apareixer: el MAPA es re-llegeix del disc.
// Reutilitzada a l'arrencada i al reinici per mort.
// ============================================================
// Taula de disc dels nivells incrustada a C1:0x4000 (MUSBANK permanent).
// Format (build.py): "LV", 1, 6 + 18 x <ondisk u16, sectors u8, crc u16>
// + pool [6][WORLD 56 B][ENEMI 40 B][C1 32 B]. Cap CHS de nivell al resident.
#define LVLCHS_N            6
#define LVLCHS_POOL_OFF     (4 + LVLCHS_N * 3 * 5)
#define LVLCHS_LEVEL_STRIDE (56 + 40 + 32)
#define LVLCHS_LEN          862
#define PAK_FLAG_EXTERNAL_C1 0x10

static u8 s_chs_buf[56];
static DiskFileDesc s_lvl_desc;

static u8 load_level_file(u8 lvl, u8 typ) {
    const u8* e;
    const u8* chs;
    u16 crc;
    u8 prev, n;
    u16 typ_stride;
    if (lvl >= LVLCHS_N) lvl = LVLCHS_N - 1;
    typ_stride = (typ == 0) ? 0 : ((typ == 1) ? 56 : 96);
    prev = bank_set(0xC1);
    if (*(const u8*)0x7C00u != 'L') {
        cpct_memcpy((void*)0x7C00u, (const void*)0x5D00u, LVLCHS_LEN);
    }
    e = (const u8*)(0x7C00u + 4u + (u16)(lvl * 3u + typ) * 5u);
    n = e[2];
    if (!n) { bank_restore(prev); return 0; }
    s_lvl_desc.ondisk_bytes = (u16)e[0] | ((u16)e[1] << 8);
    s_lvl_desc.sector_count = n;
    s_lvl_desc.chs_table = s_chs_buf;
    crc = (u16)e[3] | ((u16)e[4] << 8);
    chs = (const u8*)(0x7C00u + LVLCHS_POOL_OFF +
                      (u16)lvl * LVLCHS_LEVEL_STRIDE + typ_stride);
    cpct_memcpy(s_chs_buf, chs, (u16)n * 2u);
    bank_restore(prev);
    return load_package(&s_lvl_desc, crc);
}

static void load_level_packages(void) {
    // Carrega rapida i sequencial dels paquets de dades a 0x8320 (2a pagina oculta)
    // El motor FDC es mante ences durant la sequencia per evitar aturades/engegades.
    fdc_set_stay_on(1);

    // 1. Personatge: JAKE.ZX0 o ELWOOD.ZX0 segons g_player_choice -> Banc C7 (0x4000)
    {
        const DiskFileDesc* pdesc = g_player_choice ? &g_file_elwood : &g_file_jake;
        u16 pcrc = g_player_choice ? CRC_ELWOOD : CRC_JAKE;
        u8 ok = 0, t;
        for (t = 0; t < 3 && !ok; t++) {
            if (!fdc_load_file(0xC0, pdesc, 0xC0, (void*)0x8320)) continue;
            if (fdc_crc16((const u8*)0x8320, (u16)(pdesc->ondisk_bytes - 128)) == pcrc) ok = 1;
        }
        if (!ok) { cpct_setBorder(0x41); while (1) { } }
        {
            u8 prev = bank_set(0xC7);
            zx0_decompress((const void*)0x8320, (void*)0x4000);
            bank_restore(prev);
        }
    }

    // 2. Mon, C1 i Enemics: descriptors a la taula LVLCHS (C1:0x4000 de MUSBANK).
    // El resident no te cap taula CHS de nivell: afegeix un nivell = afegeix una entrada a LVLCHS.
    {
        u8 lvl = g_map_level;
        if (lvl >= LVLCHS_N) lvl = LVLCHS_N - 1;
        if (!load_level_file(lvl, 0)) {
            cpct_setBorder(0x42); while (1) { }
        }
        // El manifest indica si la imatge C1 va en un paquet separat.
        // El resident no coneix cap ID de nivell concret.
        if ((s_last_package_flags & PAK_FLAG_EXTERNAL_C1) && !load_level_file(lvl, 2)) {
            cpct_setBorder(0x44); while (1) { }
        }
        // Parametres del nivell (geometria, tiles, start, checkpoint...)
        level_params_load();
        if (lvl != 0) {
            // Carrega SEMPRE el codi compartit de C6 (L1ENEMI). La
            // comprovacio "0x5A00 == 0xC3" es fragil: aquest byte pot
            // ser 0xC3 per RAM inicialitzada o per un preview del FRONT,
            // i llavors se saltava la carrega i s'executava brossa a
            // 0x5A00 (freeze/reset en carregar L2-L6).
            if (!load_level_file(0, 1)) {
                cpct_setBorder(0x43); while (1) { }
            }
        }
        if (!load_level_file(lvl, 1)) {
            cpct_setBorder(0x43); while (1) { }
        }
    }

    // Aturar motor FDC un cop acabada la carrega de tots els paquets
    fdc_motor_off();

    video_init();

#ifndef PLUS_BUILD
    {
        u8* t19 = (u8*)0x8320;
        u8 i;
        u8* dst;
        u8 t_crate = 19;
        u8 prev = bank_set(0xC5);
        for (i = 0; i < 220; i++) {
            if (((const u8*)s_lv.trig_off)[(u16)i * 5] == 5) {
                t_crate = i;
                break;
            }
        }
        bank_restore(prev);

        prev = bank_set(0xC4);
        cpct_memcpy(t19, (const void*)(0x4000 + ((u16)t_crate << 6)), 64);
        bank_restore(prev);

        prev = bank_set(0xC7);
        dst = (u8*)CRATE_FLY_FRAME;
        for (i = 0; i < 64; i++) {
            *dst++ = 0x00;
            *dst++ = t19[i];
        }
        sprite_hflip_init_lut((u8*)0x7F00);
        bank_restore(prev);
    }
#endif
}

// 1:1 DOS (game.c:344 -> load_level_data a cada reinici): al morir, el mapa
// torna a l'estat inicial i discos, cors, ulleres i interrogants reapareixen.
// El DOS ho fa rellegint el mapa del disc; aqui n'hi ha prou de tornar a
// escriure els tiles que poden canviar (taula generada per tools/pack_level.py).
// M1 v7: la taula viu a C1 (forat abans dels frames) i el descriptor de dos
// punters a C1:0x76D8; aixi C6:0x4C00..0x4FB4 queda lliure per als 6 slots
// de cache d'enemics. L'item secret NO es restaura: el seu estat persisteix
// entre morts (com al DOS).
static void restore_level_tiles(void) {
    u8 prev = bank_set(0xC1);
    const u8* e = (const u8*)(*(const u16*)0x76E0u);
    u16 n = *(const u16*)e;
    e += 2;
    while (n--) {
        u8 col = e[0];
        u8 row = e[1];
        u8 tile = e[2];
        e += 3;
        bank_set(0xC5);
        ((u8*)0x4000)[((u16)row << 7) + col] = tile;
        bank_set(0xC1);
    }

    e = (const u8*)(u16)s_lv.restore_off;
    n = *(const u16*)e;
    e += 2;
    while (n--) {
        u16 off = *(const u16*)e;
        u8 tile = e[2];
        e += 3;
        bank_set(0xC5);
        ((u8*)(u16)s_lv.rooms_off)[off] = tile;
        bank_set(0xC1);
    }
    bank_restore(prev);
}

// GAME OVER: codi comu al Banc 1 (src/hud_bank.c, MUSBANK). Escriu VRAM -> 0xC0.
extern void gameover_o(void);
static void draw_gameover_banner(u8 page) {
    bc_a = page;
    call_banked(0xC0, (void*)gameover_o);
}

// El FRONT viu a C4 i el nivell hi carrega el tileset a sobre. Cal recarregar
// FRONT.BIN abans de tornar-lo a cridar (game over o nivell completat).
static void load_front_bank(void) {
    u8 ok = 0, t;
    fdc_motor_off();
    fdc_set_stay_on(1);
    for (t = 0; t < 3 && !ok; t++) {
        if (!fdc_load_file(0xC0, &g_file_front, 0xC4, (void*)0x4000)) continue;
        ok = 1;
    }
    if (!ok) { cpct_setBorder(0x4C); while (1) { } }
}
#endif

static u8  s_mn_sv_lives, s_mn_sv_hearts, s_mn_sv_vinyls, s_mn_sv_keep, s_mn_last_ticks;
i8  s_mn_move;   // M1: sense static (l'ASM del pak C6 el llegeix: _spr_key_ops)
static i8  s_mn_move_x, s_mn_move_y;
i8  s_mn_page_dx, s_mn_page_dy;  // M1 v4: sense static (guard de scroll al _spr_key_ops: amb scroll les bases de restore i draw divergeixen i l'skip nomes es segur en repòs)
u8  s_mn_jump, s_mn_crouch;  // M1: sense static (_spr_key_ops)
static u8  s_mn_grab, s_mn_cur, s_mn_up_key;
u16 s_mn_dsx, s_mn_dsy;      // M1: sense static (_spr_key_ops)

void main(void) {
    cpct_memset((void*)CRT_DATA_START, 0, CRT_DATA_LEN);
#ifdef PLUS_BUILD
    g_bank = ROM_SLOT_FRONT;
#else
    g_bank = 0xC0;
#endif
    cpct_memcpy((void*)CRT_IDATA_DST, (void*)CRT_IDATA_SRC, CRT_IDATA_LEN);
    stack_canary_init();
    cpc_install_isr();
#ifdef PLUS_BUILD
    plus_spr_init();
#endif

#ifndef PLUS_BUILD
    fdc_motor_off();
    fdc_load_file(0xC0, 0, 0, 0);
#endif

    g_map_level = 0;
    g_front_map_only = 0;
    while (1) {
        {
#ifdef PLUS_BUILD
            u8 prev = bank_set(ROM_SLOT_FRONT);
#else
            u8 prev = bank_set(0xC4);
#endif
            if (g_front_map_only) {
                g_front_map_only = 0;
                ((void(*)(void))FRONT_MAP)();
            } else {
                ((void(*)(void))FRONT_RUN)();
            }
            bank_restore(prev);
        }

    mus_stop();
    g_mus_hold = 1;

    cpct_scanKeyboard_f();
    if (cpct_isKeyPressed(Key_1)) g_map_level = 0;
    else if (cpct_isKeyPressed(Key_2)) g_map_level = 1;
    else if (cpct_isKeyPressed(Key_3)) g_map_level = 2;
    else if (cpct_isKeyPressed(Key_4)) g_map_level = 3;
    else if (cpct_isKeyPressed(Key_5)) g_map_level = 4;
    else if (cpct_isKeyPressed(Key_6)) g_map_level = 5;

    load_level_packages();

    g_mus_hold = 0;
    mus_init();

#ifdef PLUS_BUILD
    cpct_memset((void*)0x8000, 0x00, 0x4000);
    cpct_memset((void*)0xC000, 0xCF, 0x4000);
    plus_sfx_init();
#else
    cpct_memset((void*)0xC000, 0xFF, 0x4000);
    cpct_memset((void*)0x8000, 0xFF, 0x4000);
#endif

    s_mn_sv_lives = g_lives_count; s_mn_sv_hearts = g_hearts_count; s_mn_sv_vinyls = g_vinyls_count;
    s_mn_sv_keep = g_keep_counters;
    g_keep_counters = 0;
    moving_init();
    if (s_mn_sv_keep) {
        g_lives_count = s_mn_sv_lives;
        g_hearts_count = s_mn_sv_hearts;
        g_vinyls_count = s_mn_sv_vinyls;
    }
    enemy_init();
    hud_init();
    repaint_both_buffers();
    moving_draw(0, g_cam_x4, g_cam_row);
#ifdef PLUS_BUILD
    palette_restore();
#else
    moving_draw(1, g_cam_x4, g_cam_row);
#endif

    s_vx = 0; s_vy = 0;
    s_on_ground = 1; g_face = 0;
    s_jump_prev = 0; s_climb_prev = 0;
    s_crouch_hold = 0; s_in_room = 0; s_scrolling_locked = 0;
    s_carry_kind = 0; s_grab_prev = 0;
    s_down_prev = 0;
    s_drop_climb = 0;
    s_carry_state = 0; s_carry_drawn[0] = 0; s_carry_drawn[1] = 0;
    s_anim_idx = 0; s_anim_timer = 0;
    s_dazed_timer = 0;
    s_dying_timer = 0;
    s_invuln_timer = 0;
    s_have_drawn[0] = 0;
    s_have_drawn[1] = 0;
    sprite_balloon_init();
    s_mn_last_ticks = g_ticks;

    while (1) {
        u16 prev_cam_row;
#ifdef PLUS_BUILD
        u16 old_x4;
#endif
        dbg_border(0x5E);
        if (!stack_canary_ok()) {
            cpct_setBorder(0x4C);
        }
        s_mn_move = 0; s_mn_move_x = 0; s_mn_move_y = 0;
        s_mn_jump = 0; s_mn_crouch = 0; s_mn_grab = 0;

        cpct_scanKeyboard_f();
#define KEY_DOWN(k) ((u8)(~cpct_keyboardStatusBuffer[(u8)(k)] & (u8)((u16)(k) >> 8)))
        if (KEY_DOWN(Key_CursorLeft) || KEY_DOWN(Key_K) || KEY_DOWN(Joy0_Left))  { s_mn_move = -1; g_face = 1; }
        if (KEY_DOWN(Key_CursorRight) || KEY_DOWN(Key_L) || KEY_DOWN(Joy0_Right)) { s_mn_move = +1; g_face = 0; }
        if (KEY_DOWN(Key_Space) || KEY_DOWN(Joy0_Fire1)) { s_mn_grab = 1; }
        if (KEY_DOWN(Key_CursorDown) || KEY_DOWN(Key_A) || KEY_DOWN(Joy0_Down))  { s_mn_crouch = 1; }
        {
            s_mn_up_key = (u8)(KEY_DOWN(Key_CursorUp) || KEY_DOWN(Key_Q) || KEY_DOWN(Joy0_Up));
            if ((s_mn_up_key && !s_mn_grab) || KEY_DOWN(Joy0_Fire2)) { s_mn_jump = 1; }

            // 1:1 DOS Door Trigger: SPACE + UP (level.c:1210)
            if (s_mn_grab && s_mn_up_key && !s_up_prev && !s_climb_prev) {
                check_doors();
            }
            s_up_prev = s_mn_up_key;
        }
#ifdef PLUS_BUILD
        if (KEY_DOWN(Key_P)) call_banked(ROM_SLOT_MUS0, (void*)game_pause_o);
#else
        if (KEY_DOWN(Key_P)) call_banked(0xC0, (void*)game_pause_o);
#endif
#undef KEY_DOWN

        if (s_dazed_timer || s_dance_timer || s_dying_timer) {
            if (s_dazed_timer) s_dazed_timer--;
            s_mn_move = 0;
            s_mn_jump = 0;
            s_mn_crouch = 0;
            s_mn_grab = 0;
            s_vx = 0;
        }

        // Acceleració horitzontal 1:1 DOS (level.c:1724-1760)
        // g_on_ice: 0=normal (MOVE_ACC), 1=gel (acc=1), 2=rampa (acc=0, només unk2F)
        {
            i16 max_spd = s_on_ground ? SPEED_MAX : SPEED_AIR;
            u8 acc = g_on_ice ? (u8)(2 - g_on_ice) : MOVE_ACC;
            if (s_mn_move > 0)      { s_vx = (i16)(s_vx + acc); if (s_vx >  max_spd) s_vx =  max_spd; }
            else if (s_mn_move < 0) { s_vx = (i16)(s_vx - acc); if (s_vx < -max_spd) s_vx = -max_spd; }
            else {
                if (s_vx > 0) { s_vx = (i16)(s_vx - acc); if (s_vx < 0) s_vx = 0; }
                else if (s_vx < 0) { s_vx = (i16)(s_vx + acc); if (s_vx > 0) s_vx = 0; }
            }
        }

        // 1. Lògica d'entitats i efectes de tiles al Banc 5 (ascensors, aigua, escala, objectes)
        bc_b = s_mn_jump;
        bc_c = s_mn_crouch;
        bc_d = s_mn_grab;
        dbg_border(0x40);
        prev_cam_row = g_cam_row;
        moving_update();
#ifndef PLUS_BUILD
        s_mn_move_y = (i8)(g_cam_row - prev_cam_row);
#endif
        if (!s_in_room) {
            dbg_border(0x5E);
            enemy_update();
        }

        // 1:1 DOS Col·lisió Jake <-> Enemics / Projectils (level.c:1583-1658)
        if (s_invuln_timer) {
            s_invuln_timer--;
        } else if (!s_in_room && !s_dying_timer) {
            s_ps_px = (i16)(s_px8 >> 3);
            s_ps_py = (i16)(s_py8 >> 3);
            if (enemy_check_player_hit(s_ps_px, s_ps_py, s_mn_crouch)) {
                if (g_hearts_count > 0) g_hearts_count--;
                s_invuln_timer = 75; // 1:1 DOS blinking_counter = 75
#ifdef PLUS_BUILD
                plus_sfx_play(SFX_HURT);
#endif
                if (s_carry_kind) carry_abort();
                if (g_hearts_count == 0) {
                    s_dying_timer = 64; // 1:1 DOS death dance (~1.3s a 50Hz)
                    s_dazed_timer = 0;
                    s_invuln_timer = 255;
                    // ALL-001: en morir deixa anar l'escala/ascensor. Si
                    // conservem s_climb_prev, moving_bank_update retorna en
                    // mort i player_physics_step continua amb mode climbing,
                    // deixant Jake congelat a l'aire.
                    s_climb_prev = 0;
                    s_on_ground = 0;
                    s_ground_elevator = -1;
                } else {
                    if (s_climb_prev != 2) {
                        s_dazed_timer = 20;  // 1:1 DOS special_anim = 18 (estrelletes al cap)
                    }
                }
            }
        }

        if (s_dying_timer) {
            s_dying_timer--;
            if (s_dying_timer == 0) {
                if (g_lives_count <= 1) {
                    g_lives_count = 0;
                    g_checkpoint = 0;
                    mus_stop();
                    g_mus_hold = 1;
                    g_mus_ready = 0;
#ifdef PLUS_BUILD
                    plus_disable_split();
                    palette_black();
                    crtc_set_display_start(0x2000);
                    s_back_page = 0;
                    g_vram_base_hi = 0x80;
#else
                    palette_black();
                    crtc_set_display_start(0x3000);
                    load_front_bank();
                    s_back_page = 1;
                    g_vram_base_hi = 0x80;
#endif
                    g_map_level = 0;
                    g_front_map_only = 0;
                    break;
                }
                g_lives_count--;
                g_hearts_count = 3;
                g_vinyls_count = 0;
                restore_level_tiles();
                moving_respawn();
                enemy_init();
                if (g_checkpoint) {
                    s_px8 = (i16)(s_lv.chk_px * SUB);
                    s_py8 = (i16)(s_lv.chk_py * SUB);
                    g_cam_x4 = (u16)s_lv.chk_cam_x4;
                    g_cam_row = (u16)s_lv.chk_cam_row;
                } else {
                    s_px8 = (i16)(s_lv.start_px * SUB);
                    s_py8 = (i16)(s_lv.start_py * SUB);
                    g_cam_x4 = (u16)s_lv.cam0_x4;
                    g_cam_row = (u16)s_lv.cam0_row;
                }
                s_vx = 0; s_vy = 0;
                s_crouch_hold = 0;
                s_jump_prev = 0;
                s_climb_prev = 0;
                s_grab_prev = 0;
                s_up_prev = 0;
                s_down_prev = 0;
                s_drop_climb = 0;
                s_on_ground = 1;
                s_ground_elevator = -1;
                s_invuln_timer = 75;
                s_dazed_timer = 0;
                s_in_room = 0;
                s_scrolling_locked = 0;
                s_carry_kind = 0;
                s_carry_state = 0;
                s_carry_drawn[0] = 0;
                s_carry_drawn[1] = 0;
                s_have_drawn[0] = 0;
                s_have_drawn[1] = 0;
                s_rep_n = 0;
                enemy_room_exit(0, 0);
#ifdef PLUS_BUILD
                plus_disable_split();
#endif
                palette_black();
                repaint_both_buffers();
                moving_draw(0, g_cam_x4, g_cam_row);
#ifndef PLUS_BUILD
                moving_draw(1, g_cam_x4, g_cam_row);
#endif
                palette_restore();
                prev_cam_row = g_cam_row;
            }
        }

        if (s_on_ground && s_ground_elevator >= 0) {
            MovingElevator* e = &g_mag_elevators[(u8)s_ground_elevator];
            i16 hw = s_lv.mover_half_width;
            s_ps_px = (i16)(s_px8 >> 3);
            if (s_ps_px + 8 > e->center_x - hw &&
                s_ps_px + 8 < e->center_x + hw) {
                i16 next_py = (i16)((s_py8 + e->delta_y * SUB) >> 3);
                u16 c_l = (u16)((s_ps_px + 4) >> 3);
                u16 c_r = (u16)((s_ps_px + 11) >> 3);
                u8 blocked = 0;
                if (e->delta_y < 0) {
                    s_ps_head_row = (u16)(next_py >> 4);
                    if (is_ceiling_solid(c_l, s_ps_head_row) ||
                        (c_r != c_l && is_ceiling_solid(c_r, s_ps_head_row))) {
                        blocked = 1;
                    }
                } else if (e->delta_y > 0) {
                    s_ps_feet_row = (u16)((next_py + PH - 1) >> 4);
                    if ((tile_flags(c_l, s_ps_feet_row) & 2) ||
                        (c_r != c_l && (tile_flags(c_r, s_ps_feet_row) & 1))) {
                        blocked = 1;
                    }
                }
                if (blocked) {
                    s_ground_elevator = -1;
                    s_on_ground = 0;
                } else {
                    s_py8 = (i16)(s_py8 + e->delta_y * SUB);
                }
            } else {
                s_ground_elevator = -1;
                s_on_ground = 0;
            }
        }

        // 2. Pas de física genèrica de col·lisió sòlida al motor resident
        dbg_border(0x57);
        {
            u8 edge = (u8)(s_mn_crouch && !s_down_prev);
            s_down_prev = s_mn_crouch;
            if (edge) s_drop_climb = 1;
            if (s_climb_prev == 1) s_drop_climb = 0;
            s_ps_drop = (u8)(edge | ((s_mn_crouch || s_drop_climb) ? 2 : 0));
        }
        if (s_climb_prev != 3) {
            player_physics_step(g_belt_push, s_climb_prev, s_mn_jump, (u8)(s_mn_crouch || s_crouch_hold));
        }

        // 3. Càmera i deadzone
#ifdef PLUS_BUILD
        {
            u16 max_xpx = (u16)((s_lv.map_w_x2 - PLAY_CHARS) << 2);
            old_x4 = g_cam_x4;
            s_ps_px = (i16)(s_px8 >> 3);
            s_ps_py = (i16)(s_py8 >> 3);
            if (!s_scrolling_locked && !s_dying_timer) {
                i16 sx = (i16)(s_ps_px - (i16)g_cam_x_px);
                i16 sy = (i16)(s_ps_py - (i16)(g_cam_row << 3));
                if (sx > DEAD_R && g_cam_x_px < max_xpx) {
                    u16 d = (u16)(sx - DEAD_R);
                    if (d > 4) d = 4;
                    g_cam_x_px = (g_cam_x_px + d > max_xpx) ? max_xpx : (u16)(g_cam_x_px + d);
                } else if (sx < DEAD_L && g_cam_x_px > 0) {
                    u16 d = (u16)(DEAD_L - sx);
                    if (d > 4) d = 4;
                    g_cam_x_px = (d > g_cam_x_px) ? 0 : (u16)(g_cam_x_px - d);
                }
                if (sy > DEAD_B) {
                    u16 d = ((u16)(sy - DEAD_B) + 7) >> 3;
                    if (d > 2) d = 2;
                    if (g_cam_row + d > s_lv.max_cam_row) d = s_lv.max_cam_row - g_cam_row;
                    g_cam_row += d;
                    s_cam_ydir = 0;
                } else if (g_cam_row > 0 && (sy < DEAD_T || (s_cam_ydir && sy < 80))) {
                    u16 d = ((u16)(80 - sy) + 7) >> 3;
                    if (d > 2) d = 2;
                    if (d > g_cam_row) d = g_cam_row;
                    g_cam_row -= (u16)d;
                    s_cam_ydir = 1;
                } else {
                    s_cam_ydir = 0;
                }
            }
            s_mn_move_y = (i8)((i16)g_cam_row - (i16)prev_cam_row);
            g_cam_y_px = (u16)(g_cam_row << 3);
            {
                u16 nx4 = (u16)((g_cam_x_px + 3u) >> 2);
                u8 h = (u8)((nx4 << 2) - g_cam_x_px);
                s_mn_move_x = (i8)((i16)nx4 - (i16)old_x4);
                g_cam_x4 = nx4;
                s_plus_sscr = s_in_room ? 0u : (u8)(0x80u | (u8)(h << 2));
            }
            {
                i16 screen_x = (i16)((s_ps_px - (i16)(g_cam_x4 * 4)) >> 1);
                i16 screen_y = (i16)(s_ps_py - (i16)(g_cam_row * 8));
                if (screen_x < 0) screen_x = 0;
                if (screen_x > (80 - SPR_WB)) screen_x = (80 - SPR_WB);
                if (screen_y < 0) screen_y = 0;
                if (screen_y > (160 - PH)) screen_y = (160 - PH);
                s_mn_dsx = (u16)screen_x;
                s_mn_dsy = (u16)screen_y;
            }
        }

        s_mn_page_dx = 0;
        s_mn_page_dy = 0;
        g_vram_start = camera_ma(g_cam_x4, g_cam_row);
        s_mn_cur = select_player_anim(s_climb_prev, s_mn_move, s_mn_jump, s_mn_crouch, (i16)(s_ps_py - (i16)g_cam_y_px));

        // Fase A: pre-pintat vertical fora de pantalla (old_x4 evita solapament amb el frame visible)
        if (!s_in_room && s_mn_move_y != 0) {
            u8 i;
            if (s_mn_move_y > 0) {
                for (i = 0; i < (u8)s_mn_move_y && i < 4; i++)
                    render_row(old_x4, g_cam_row, (u8)(19 - i));
            } else {
                for (i = 0; i < (u8)(-s_mn_move_y) && i < 4; i++)
                    render_row(old_x4, g_cam_row, i);
            }
        }

        // Fase B: espera final de camp visible (PRI=178 + mus_play), ritme 25 Hz
        dbg_border(0x54);
        plus_wait_frame_end();
        if ((u8)(g_ticks - s_mn_last_ticks) < 7) {
            plus_wait_frame_end();
        }
        s_mn_last_ticks = g_ticks;

        // Fase C: commit atomic en blanking abans de scanline 0
        crtc_set_display_start((u16)(0x2000u + g_vram_start));
        plus_set_scroll(s_plus_sscr);

        dbg_border(0x4C);
        if (!s_in_room) {
            moving_restore(0, (s_mn_move_x != 0 || s_mn_move_y != 0));
            moving_popup_restore(0);
            dbg_border(0x57);
            if (s_mn_move_x > 0) {
                if (s_mn_move_x > 1) render_column(g_cam_x4, g_cam_row, 38);
                render_column(g_cam_x4, g_cam_row, 39);
            } else if (s_mn_move_x < 0) {
                render_column(g_cam_x4, g_cam_row, 0);
                if (s_mn_move_x < -1) render_column(g_cam_x4, g_cam_row, 1);
            }
            world_flush_repaints();
            moving_draw(0, g_cam_x4, g_cam_row);
            bc_a = 0;
            moving_draw_conveyor_tiles();
        } else {
            world_flush_repaints();
        }

        dbg_border(0x52);
        {
            u8 use_exp = (u8)(g_grate_enable == 0);
            u8 prev_b = bank_set(use_exp
                ? (u8)(ROM_SLOT_PLAYEREXP_BASE + (g_player_choice ? 2 : 0) + (g_face ? 1 : 0))
                : ROM_SLOT_PLAYERS);
            i16 cam_x = (i16)g_cam_x_px;
            i16 cam_y = (i16)g_cam_y_px;
            if (s_climb_prev != 3 && (s_dying_timer || !(s_invuln_timer & 2))) {
                i16 px_s = (i16)(s_ps_px - cam_x);
                i16 py_s = (i16)(s_ps_py - cam_y);
                if (use_exp) {
                    const u8* fbase = (const u8*)(0xC000u + ((u16)s_mn_cur << 9));
                    g_plus_spr_expanded = 1;
                    plus_put_c7_slot(0, fbase, px_s, py_s, 16, g_face, 0,
                                     &s_plus_pl_key[0], s_mn_cur);
                    plus_put_c7_slot(1, fbase + 256, px_s, (i16)(py_s + 16), 14, g_face, 0,
                                     &s_plus_pl_key[1], s_mn_cur);
                    g_plus_spr_expanded = 0;
                } else {
                    const u8* fbase = (const u8*)((g_player_choice ? 0xDC00u : 0xC000u) +
                                                  ((u16)s_mn_cur << 8) - ((u16)s_mn_cur << 4));
                    u8 gf = (u8)(0x80u | (g_grate_base_y << 2) | g_grate_phase_x);
                    plus_put_c7_slot(0, fbase, px_s, py_s, 16, g_face, gf,
                                     &s_plus_pl_key[0], s_mn_cur);
                    plus_put_c7_slot(1, fbase + 128, px_s, (i16)(py_s + 16), 14, g_face, gf,
                                     &s_plus_pl_key[1], s_mn_cur);
                }
            } else {
                g_plus_spr_expanded = 0;
                plus_spr_hide(0);
                plus_spr_hide(1);
            }
            if (use_exp) bank_set(ROM_SLOT_PLAYERS);

            if (s_carry_kind == 1) {
                if (!s_carry_state && (s_invuln_timer & 2)) {
                    plus_spr_hide(2);
                } else {
                    i16 cx = s_carry_state ? (i16)(s_carry_x >> 3) : (i16)(s_ps_px + 4);
                    i16 cy = s_carry_state ? (i16)(s_carry_y >> 3) : (i16)(s_ps_py - 15);
                    u8 gf = 0;
                    u8 sv_gl = g_grate_left, sv_gr = g_grate_right;
                    if (!s_carry_state && g_grate_enable) {
                        g_grate_left = (sv_gl > 4) ? (u8)(sv_gl - 4) : 0;
                        g_grate_right = (sv_gr == 16) ? 16 : ((sv_gr > 4) ? (u8)(sv_gr - 4) : 0);
                        if (g_grate_left < g_grate_right)
                            gf = (u8)(0x80u | (((g_grate_base_y + 1) & 7u) << 2) | g_grate_phase_x);
                    }
                    plus_put_c7_slot(2, (const u8*)(0xFAE0u + ((u16)g_map_level << 7)),
                                     (i16)(cx - cam_x), (i16)(cy - cam_y), 16,
                                     0, gf, &s_plus_carry_key[0], (u16)(0x20u + g_map_level));
                    g_grate_left = sv_gl;
                    g_grate_right = sv_gr;
                }
                plus_spr_hide(3);
            } else if (s_carry_kind == 2) {
                i16 bx = s_carry_state ? (i16)(s_carry_x >> 3) : s_ps_px;
                i16 by = s_carry_state ? (i16)(s_carry_y >> 3) : s_ps_py;
                i16 bsx = (i16)(bx - cam_x);
                i16 bsy = (i16)(by - cam_y);
                if (s_carry_state && (bsx < -8 || bsx > 152 || bsy < 28 || bsy >= 180)) {
                    s_carry_kind = 0;
                    s_carry_state = 0;
                    plus_spr_hide(2);
                    plus_spr_hide(3);
                } else {
                    plus_put_c7_slot(2, (const u8*)0xF880u, (i16)(bsx + 4), (i16)(bsy - 28), 16,
                                     0, 0, &s_plus_carry_key[0], 0x21u);
                    plus_put_c7_slot(3, (const u8*)0xF900u, (i16)(bsx + 4), (i16)(bsy - 12), 12,
                                     0, 0, &s_plus_carry_key[1], 0x22u);
                }
            } else if (s_carry_kind == 8) {
                i16 ux = (i16)(s_ps_px - cam_x);
                i16 uy = (i16)(s_ps_py - 31 - cam_y);
                plus_put_c7_slot(2, (const u8*)0xF960u, ux, uy, 16,
                                 0, 0, &s_plus_carry_key[0], 0x23u);
                plus_put_c7_slot(3, (const u8*)0xF9E0u, ux, (i16)(uy + 16), 16,
                                 0, 0, &s_plus_carry_key[1], 0x24u);
            } else {
                plus_spr_hide(2);
                plus_spr_hide(3);
            }

            if (g_plus_bubble_on) {
                plus_put_c7_slot(15, (const u8*)0xFA60u, (i16)(g_plus_bubble_wx - 2 - cam_x),
                                 (i16)(g_plus_bubble_wy - 4 - cam_y), 16, 0, 0,
                                 &s_plus_bub_key, 0x25u);
            } else if (s_plus_bub_key != 0xFFFFu) {
                plus_spr_hide(15);
                s_plus_bub_key = 0xFFFFu;
            }
            bank_restore(prev_b);
        }
        if (!s_in_room) {
            enemy_draw(0);
        }

        dbg_border(0x47);
        plus_spr_flush();
        hud_render(0, 0);

        if (s_dying_timer && g_lives_count <= 1) {
            draw_gameover_banner(0);
        }

        s_back_page = 0;
        g_vram_base_hi = 0x80;
        s_pending_x = 0;
        s_pending_y = 0;
#else
        {
            s_ps_px = (i16)(s_px8 >> 3);
            s_ps_py = (i16)(s_py8 >> 3);
            if (!s_scrolling_locked && !s_dying_timer) {
                i16 sy = (i16)(s_ps_py - (i16)(g_cam_row * 8));
                i16 sx = (i16)(s_ps_px - (i16)(g_cam_x4 * 4));
                if (sx > DEAD_R && g_cam_x4 < (u16)(s_lv.map_w_x2 - PLAY_CHARS)) {
                    g_cam_x4++;
                    s_mn_move_x = 1;
                } else if (sx < DEAD_L && g_cam_x4 > 0) {
                    g_cam_x4--;
                    s_mn_move_x = -1;
                }
                if (sy > DEAD_B) {
                    u16 d = ((u16)(sy - DEAD_B) + 7) >> 3;
                    if (d > 2) d = 2;
                    if (g_cam_row + d > s_lv.max_cam_row) d = s_lv.max_cam_row - g_cam_row;
                    g_cam_row += d;
                    s_mn_move_y = (i8)d;
                    s_cam_ydir = 0;
                } else if (g_cam_row > 0 && (sy < DEAD_T || (s_cam_ydir && sy < 80))) {
                    u16 d = ((u16)(80 - sy) + 7) >> 3;
                    if (d > 2) d = 2;
                    if (d > g_cam_row) d = g_cam_row;
                    g_cam_row -= (u16)d;
                    s_mn_move_y = (i8)(-(i8)d);
                    s_cam_ydir = 1;
                } else {
                    s_cam_ydir = 0;
                }
            }
            {
                i16 screen_x = (i16)((s_ps_px - (i16)(g_cam_x4 * 4)) >> 1);
                i16 screen_y = (i16)(s_ps_py - (i16)(g_cam_row * 8));
                if (screen_x < 0) screen_x = 0;
                if (screen_x > (80 - SPR_WB)) screen_x = (80 - SPR_WB);
                if (screen_y < 0) screen_y = 0;
                if (screen_y > (160 - PH)) screen_y = (160 - PH);
                s_mn_dsx = (u16)screen_x;
                s_mn_dsy = (u16)screen_y;
            }
        }

        s_mn_page_dx = (i8)(s_pending_x + s_mn_move_x);
        s_mn_page_dy = (i8)(s_pending_y + s_mn_move_y);
        g_vram_start = camera_ma((u16)(g_cam_x4 - s_mn_page_dx),
                                 (u16)(g_cam_row - s_mn_page_dy));

        dbg_border(0x4C);
        sprite_restore_balloon();
        s_spr_clean = 0;
        if (s_have_drawn[s_back_page]) {
            // M1 dirty-flag (ASM al pak C6, slot 7): si aquesta passada no
            // pintara res de nou (repos pur, cap anim ciclica), la pantalla
            // ja te els pixels correctes: skip del restore I del draw (el
            // blit tambe desa el fons: amb la pantalla sense restaurar
            // desaria el propi sprite al buffer C7 i enverinaria el restore
            // del proper moviment -> "clon"; vist en test real 20/11).
            if (!s_rep_n && s_page_conveyor_phase[s_back_page] == s_conveyor_phase) enemy_spr_key(0);
            if (s_spr_clean) {
                // idempotent: skip del restore
            } else {
                sprite_restore_player();
                s_have_drawn[s_back_page] = 0;
            }
        }
        carry_restore(s_back_page);
        if (!s_in_room) {
            enemy_restore(s_back_page);
            moving_restore(s_back_page, (s_mn_move_x != 0 || s_mn_move_y != 0));
            moving_popup_restore(s_back_page);
            dbg_border(0x57);
            sync_backbuffer(s_mn_page_dx, s_mn_page_dy, g_cam_x4, g_cam_row);
            bc_a = s_back_page;
            moving_draw_conveyor_tiles();
        }
        world_flush_repaints();
        g_vram_start = camera_ma(g_cam_x4, g_cam_row);
        dbg_border(0x47);
        hud_render(s_back_page, (s_mn_page_dx != 0 || s_mn_page_dy != 0));
        s_mn_cur = select_player_anim(s_climb_prev, s_mn_move, s_mn_jump, s_mn_crouch, (i16)s_mn_dsy);

        dbg_border(0x52);
        if (!s_in_room) {
            moving_draw(s_back_page, g_cam_x4, g_cam_row);
            enemy_draw(s_back_page);
        }

        carry_draw(s_back_page);

        g_spr_y = (u8)s_mn_dsy;
        g_spr_x = (u8)s_mn_dsx;

        if (s_climb_prev != 3 && (s_dying_timer || !(s_invuln_timer & 2))) {
            u8 spr_mode = 0;
            if (!s_spr_clean) spr_mode = 2;
            else if (g_spr_tile_stomp || s_mn_cur != s_spr_last_cur[s_back_page]) spr_mode = 1;
            g_spr_tile_stomp = 0;
            if (spr_mode == 1) sprite_restore_player();
            if (spr_mode) {
                const u8* fr_addr = (const u8*)(u16)(PLAYER_FRAMES_BASE + ((u16)s_mn_cur << 9) - ((u16)s_mn_cur << 5));
                u8 prev_b = bank_set(PLAYER_FRAMES_BANK);
                if (g_face == 0) {
                    sprite_blit_player(fr_addr);
                } else {
                    sprite_hflip(fr_addr, (u8*)0x7840);
                    sprite_blit_player((const u8*)0x7840);
                }
                bank_restore(prev_b);
                s_have_drawn[s_back_page] = 1;
                enemy_spr_key(1);   // desa la clau (pos/sentit)
                s_spr_last_cur[s_back_page] = s_mn_cur;   // i l'anim
            }
        } else {
            s_have_drawn[s_back_page] = 0;
        }

        if (s_carry_kind == 2) {
            if (!s_carry_state) {
                sprite_blit_balloon();
            } else {
                i16 bx = (i16)(( (s_carry_x >> 3) - (i16)(g_cam_x4 * 4) ) >> 1);
                i16 by = (i16)((s_carry_y >> 3) - (i16)(g_cam_row * 8));
                if (bx >= 0 && bx <= (80 - SPR_WB) && by >= 28 && by < 180) {
                    g_spr_x = (u8)bx;
                    g_spr_y = (u8)by;
                    sprite_blit_balloon();
                    g_spr_x = (u8)s_mn_dsx;
                    g_spr_y = (u8)s_mn_dsy;
                } else {
                    s_carry_kind = 0;
                    s_carry_state = 0;
                }
            }
        }
        else if (s_carry_kind == 8) sprite_blit_umbrella();

        if (s_dying_timer && g_lives_count <= 1) {
            draw_gameover_banner(s_back_page);
        }

        dbg_border(0x54);
        cpc_wait_vsync_start();
        if ((u8)(g_ticks - s_mn_last_ticks) < 7) {
            cpc_wait_vsync_start();
        }
        s_mn_last_ticks = g_ticks;
        crtc_set_display_start((u16)((s_back_page == 1 ? 0x2000 : 0x3000) + g_vram_start));

        s_back_page ^= 1;
        g_vram_base_hi = (s_back_page == 1) ? 0x80 : 0xC0;
        s_pending_x = s_mn_move_x;
        s_pending_y = s_mn_move_y;
#endif

        // 1:1 DOS (level.c): 50 frames de celebracio i despres mapa/nivell
        // seguent; al darrer nivell es torna al primer.
        if (g_level_complete) {
            if (s_complete_wait < 50) {
                s_complete_wait++;
            } else {
                s_complete_wait = 0;
                g_level_complete = 0;
                if (g_map_level < 5) {
                    g_map_level++;
                    g_front_map_only = 1;
                } else {
                    g_map_level = 0;
                    g_front_map_only = 0;
                }
                mus_stop();
                g_mus_hold = 1;
                g_mus_ready = 0;
#ifdef PLUS_BUILD
                plus_disable_split();
                palette_black();
                crtc_set_display_start(0x2000);
                s_back_page = 0;
                g_vram_base_hi = 0x80;
#else
                palette_black();
                crtc_set_display_start(0x3000);
                load_front_bank();
                s_back_page = 1;
                g_vram_base_hi = 0x80;
#endif
                g_keep_counters = 1;   // el nivell seguent hereta comptadors
                break;
            }
        }
    }
    }
}



