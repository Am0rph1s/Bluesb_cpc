// ============================================================
// moving_bank.c - Mòdul de Nivell i Entitats al Banc 5 (CP-2.2)
// ------------------------------------------------------------
// Aquest mòdul s'enllaça a 0x6E00 (finestra 0x4000, Banc 5) i
// conté les particularitats del nivell (src/level_pkg.h generat per
// tools/pack_level.py), l'animació de tiles basada en TRIG.BIN,
// els ascensors/entitats i els efectes dels tiles sobre en Jake.
// Com que viu al Banc 5 (0xC5), el mapa (0x4000) i el TRIG compacte
// (trig_off de LevelParams) estan mapejats directament sense commutar bancs.
// ============================================================

#include "cpctelera.h"
#include "bank.h"
#include "moving.h"
#include "sprite.h"
#include "level_pkg.h"
#include "level_params.h"
#include "mus.h"

#define MAP_PTR  ((const u8*)0x4000)
#define MAP_MUT  ((u8*)0x4000)
#define TP_B6   3
#define TP_AVT  4

#define SUB           8
#define PH            30
#define ELEVATOR_WAIT 33

extern void render_tile_world(u8 tile_index, u16 col, u16 row,
                              u16 cam_x4, u16 cam_row);
extern void render_span_world(u16 col_row, u16 tile_cnt);

extern const u8* b5_trig_ptr(u8 col, u8 row);
extern u8 b5_tile_type(u8 col, u8 row);
extern void b5_set_tile(u8 col, u8 row, u8 new_tile);
extern void b5_world_reset_tile(u8 col, u8 row);
extern void moving_bank_push(void);
#if LEVEL_ID == 5
extern void mus_load_c5(void);
extern volatile u8 g_player_choice;
#endif

static u8  s_popup_idx;
static i16 s_popup_wx;
static i16 s_popup_wy;
u16 s_popup_dst[2];
u8  s_popup_bg[2][30];

#if LEVEL_SCAFFOLD_COUNT > 0
static u8 s_scaff_t_cl, s_scaff_t_cr, s_scaff_t_el, s_scaff_t_er, s_scaff_t_bg;

static void b5_scaff_copy(void) __naked {
    __asm
    ld c, a
    ld b, d
    call _b5_map_ptr_cb
    ld a, (hl)
    dec hl
    ld d, (hl)
    ld b, e
    ld e, a
    push bc
    push de
    call bsc_put$
    pop de
    pop bc
    dec c
    ld e, d
bsc_put$:
    ld a, (_g_cam_row)
    srl a
    ld l, a
    ld a, b
    sub l
    cp #11
    jr nc, bsc_mem$
    ld a, (_g_cam_x4)
    srl a
    ld l, a
    ld a, c
    sub l
    cp #21
    jr nc, bsc_mem$
    ld a, e
    push af
    inc sp
    ld l, b
    ld a, c
    call _b5_set_tile
    ret
bsc_mem$:
    call _b5_map_ptr_cb
    ld (hl), e
    ret
_b5_map_ptr_cb:
    ld a, b
    srl a
    ld h, a
    ld a, c
    jr nc, bmp_0$
    or #0x80
bmp_0$:
    ld l, a
    set 6, h
    ret
_b5_y_row_ix:
    ld a, 2(ix)
    ld l, 3(ix)
_b5_y_row:
    srl l
    rra
    srl l
    rra
    srl l
    rra
    srl l
    rra
    ret
_b5_is_solid:
    push bc
    push de
    ld l, a
    ld a, c
    call _b5_tile_type
    cp #1
    pop de
    pop bc
    ret
    __endasm;
}
#endif

#if LEVEL_PRESS_COUNT > 0
static void b5_press_put(u8 col, u8 row, u8 tile) {
    if ((u8)(row - (u8)(g_cam_row >> 1)) < 11 &&
        (u8)(col - (u8)(g_cam_x4 >> 1)) < 21) {
        b5_set_tile(col, row, tile);
    } else {
        MAP_MUT[((u16)row << 7) + col] = tile;
    }
}
#endif

#if LEVEL_ID == 3
static u8 s_pipe_ud; // DOS unk54: 0=cap, 1=avall, 2=amunt
static u8 s_pipe_lr; // DOS unk55: 0=cap, 1=dreta, 2=esquerra
static u8 s_pipe_st; // DOS unk56: 0=fora, 1..9=tram actual
#endif
#if LEVEL_ID == 5
static u16 s_concert_counter;
#endif

void moving_bank_respawn(void) {
    u8 i;
    MovingElevator* e;

    g_popup_timer = 0;
    g_popup_drawn[0] = g_popup_drawn[1] = 0;
#if LEVEL_ID == 3
    s_pipe_ud = 0;
    s_pipe_lr = 0;
    s_pipe_st = 0;
#endif
#if LEVEL_ID == 5
    s_concert_counter = 0;
#endif

#if LEVEL_INST_TILE != 0
    MAP_MUT[(LEVEL_INST_ROW << 7) + LEVEL_INST_COL] = LEVEL_INST_TILE;
#endif

    s_conveyor_phase = 0;
    s_conveyor_tick = 0;
    s_page_conveyor_phase[0] = s_page_conveyor_phase[1] = 0xFF;

    bc_a = (u16)s_level_anim_spans;
    bc_b = LEVEL_ANIM_SPAN_COUNT;
    bc_c = (u16)s_anim_data;
    bc_d = (u16)s_anim_off;
    bc_e = (u16)s_anim_len;
    anim_init_c5();

    __asm
    ld hl, #_g_mag_elevators
    ld (hl), #0
    ld de, #_g_mag_elevators + 1
    ld bc, #127
    ldir
    __endasm;

#if LEVEL_SCAFFOLD_COUNT > 0
#define LEVEL_ACTIVE_ELEV_COUNT LEVEL_SCAFFOLD_COUNT
#elif LEVEL_ELEVATOR_COUNT > 0
#define LEVEL_ACTIVE_ELEV_COUNT LEVEL_ELEVATOR_COUNT
#else
#define LEVEL_ACTIVE_ELEV_COUNT 0
#endif

#if LEVEL_ACTIVE_ELEV_COUNT > 0
    e = g_mag_elevators;
    for (i = 0; i < LEVEL_ACTIVE_ELEV_COUNT; i++, e++) {
        e->center_x = s_bank_start_x[i];
        e->y = s_bank_start_y[i];
        e->direction = -1;
        e->map_col = s_bank_map_col[i];
    }
#endif

#if LEVEL_SCAFFOLD_COUNT > 0
    __asm
    push ix
    ld ix, #_g_mag_elevators
    ld b, #LEVEL_SCAFFOLD_COUNT
sr_loop$:
    push bc
    call _b5_y_row_ix
    ld d, a
    ld c, 6(ix)
    ld b, d
    dec b
    call _b5_map_ptr_cb
    ld a, (_s_scaff_t_er)
    ld (hl), a
    dec hl
    ld a, (_s_scaff_t_el)
    ld (hl), a
sr_up$:
    dec b
    jr z, sr_dn_init$
    ld a, b
    call _b5_is_solid
    jr z, sr_dn_init$
    call _b5_map_ptr_cb
    ld a, (_s_scaff_t_cr)
    ld (hl), a
    dec hl
    ld a, (_s_scaff_t_cl)
    ld (hl), a
    jr sr_up$
sr_dn_init$:
    ld b, d
sr_dn$:
    ld a, b
    cp #LEVEL_MAP_H
    jr nc, sr_next$
    call _b5_is_solid
    jr z, sr_next$
    call _b5_map_ptr_cb
    ld a, (_s_scaff_t_bg)
    ld (hl), a
    dec hl
    ld (hl), a
    inc b
    jr sr_dn$
sr_next$:
    ld de, #16
    add ix, de
    pop bc
    dec b
    jp nz, sr_loop$
    pop ix
    __endasm;
#endif

#if LEVEL_PRESS_COUNT > 0
    e = &g_mag_elevators[MAG_ELEVATOR_COUNT];
    for (i = 0; i < LEVEL_PRESS_COUNT; i++, e++) {
        u8 col = s_bank_press_map_col[i];
        u8 r0 = (u8)(s_bank_press_y[i] >> 4);
        u16 idx = ((u16)r0 << 7) + col;
        e->center_x = s_bank_press_x[i];
        e->y = s_bank_press_y[i];
        e->direction = -1;
        e->map_col = col;
        MAP_MUT[idx] = MAP_PTR[idx + 1];
        MAP_MUT[idx - 1] = MAP_PTR[idx + 2];
        idx -= 128;
        MAP_MUT[idx] = MAP_PTR[idx + 1];
        MAP_MUT[idx - 1] = MAP_PTR[idx + 2];
    }
    // L2: stagger the adjacent pair by about half a cycle.
    g_mag_elevators[MAG_ELEVATOR_COUNT].wait = 26;
    g_mag_elevators[MAG_ELEVATOR_COUNT + 1].direction = 1;
    g_mag_elevators[MAG_ELEVATOR_COUNT + 1].wait = 40;
#endif
}

void moving_bank_init(void) {
    g_cam_x4 = LEVEL_CAM0_X4;
    g_cam_row = LEVEL_CAM0_ROW;
    s_px8 = (i16)(LEVEL_START_PX * SUB);
    s_py8 = (i16)(LEVEL_START_PY * SUB);

    g_vinyls_count = 0;
    g_hearts_count = 3;
    g_lives_count = 3;
    g_has_instrument = 0;
    g_level_complete = 0;
    g_checkpoint = 0;
    s_dance_timer = 0;

#if LEVEL_SCAFFOLD_COUNT > 0
    __asm
    ld a, (_s_bank_map_col)
    ld c, a
    ld hl, (_s_bank_start_y)
    ld a, l
    ld l, h
    call _b5_y_row
    ld b, a
    call _b5_map_ptr_cb
    ld a, (hl)
    ld (_s_scaff_t_bg), a
    dec b
    call _b5_map_ptr_cb
    ld a, (hl)
    ld (_s_scaff_t_er), a
    dec hl
    ld a, (hl)
    ld (_s_scaff_t_el), a
    dec b
    call _b5_map_ptr_cb
    ld a, (hl)
    ld (_s_scaff_t_cr), a
    dec hl
    ld a, (hl)
    ld (_s_scaff_t_cl), a
    __endasm;
#endif

    moving_bank_respawn();
}

void moving_bank_find(void) __naked {
#if LEVEL_SCAFFOLD_COUNT == 0 && LEVEL_ELEVATOR_COUNT == 0 && LEVEL_PRESS_COUNT == 0
    __asm
    ld hl, #-1
    ld (_bc_r), hl
    ret
    __endasm;
#else
    __asm
    ld hl, (_bc_d)
    bit 7, h
    jr z, mbf_start$
mbf_none$:
    ld hl, #-1
    ld (_bc_r), hl
    ret
mbf_start$:
    push ix
    __endasm;

#if LEVEL_SCAFFOLD_COUNT > 0
    __asm
    ld ix, #_g_mag_elevators
    ld b, #LEVEL_SCAFFOLD_COUNT
    ld c, #0
mbf_scaff_loop$:
    ; Check X: (u16)(center_x - bc_a + 3) < 23  (|px + 8 - center_x| < 12)
    ld l, 0 (ix)
    ld h, 1 (ix)
    ld de, (_bc_a)
    or a
    sbc hl, de
    ld de, #3
    add hl, de
    ld de, #23
    or a
    sbc hl, de
    jr nc, mbf_scaff_next$
    ; surface = e->y - 20 (SCAFFOLD_OBJECT_H)
    ld l, 2 (ix)
    ld h, 3 (ix)
    ld de, #-20
    add hl, de
    ; check bc_b <= surface + 4  <=>  (surface + 4) - bc_b >= 0
    push hl
    ld de, #4
    add hl, de
    ld de, (_bc_b)
    or a
    sbc hl, de
    pop hl
    jp m, mbf_scaff_next$
    ; check bc_c >= surface  <=>  bc_c - surface >= 0
    ld de, (_bc_c)
    ex de, hl
    or a
    sbc hl, de
    jp m, mbf_scaff_next$
    ; Found! *(i16*)bc_e = surface - 30
    ex de, hl
    ld de, #-30
    add hl, de
    ld de, (_bc_e)
    ld a, l
    ld (de), a
    inc de
    ld a, h
    ld (de), a
    ; bc_r = c
    ld l, c
    ld h, #0
    ld (_bc_r), hl
    pop ix
    ret
mbf_scaff_next$:
    ld de, #16
    add ix, de
    inc c
    djnz mbf_scaff_loop$
    __endasm;
#elif LEVEL_ELEVATOR_COUNT > 0
    __asm
    ld ix, #_g_mag_elevators
    ld b, #LEVEL_ELEVATOR_COUNT
    ld c, #0
mbf_elev_loop$:
    ; Check X: (u16)(center_x - bc_a - 1) < 15  (px + 8 in [center_x - 7, center_x + 7])
    ld l, 0 (ix)
    ld h, 1 (ix)
    ld de, (_bc_a)
    or a
    sbc hl, de
    dec hl
    ld de, #15
    or a
    sbc hl, de
    jr nc, mbf_elev_next$
    ; surface = e->y - 14 (ELEVATOR_OBJECT_H)
    ld l, 2 (ix)
    ld h, 3 (ix)
    ld de, #-14
    add hl, de
    ; check bc_b <= surface + 4  <=>  (surface + 4) - bc_b >= 0
    push hl
    ld de, #4
    add hl, de
    ld de, (_bc_b)
    or a
    sbc hl, de
    pop hl
    jp m, mbf_elev_next$
    ; check bc_c >= surface  <=>  bc_c - surface >= 0
    ld de, (_bc_c)
    ex de, hl
    or a
    sbc hl, de
    jp m, mbf_elev_next$
    ; Found! *(i16*)bc_e = surface - 30
    ex de, hl
    ld de, #-30
    add hl, de
    ld de, (_bc_e)
    ld a, l
    ld (de), a
    inc de
    ld a, h
    ld (de), a
    ; bc_r = c
    ld l, c
    ld h, #0
    ld (_bc_r), hl
    pop ix
    ret
mbf_elev_next$:
    ld de, #16
    add ix, de
    inc c
    djnz mbf_elev_loop$
    __endasm;
#endif

    // Premses (op11, level_obj_type[22] == 2 al DOS): no son plataformes trepitjables.

    __asm
    pop ix
    jr mbf_none$
    __endasm;
#endif
}

static void b5_update_entities_and_spans(void) {
#if LEVEL_SCAFFOLD_COUNT == 0 && (LEVEL_ELEVATOR_COUNT > 0 || LEVEL_PRESS_COUNT > 0)
    u8 i;
#endif
#if LEVEL_SCAFFOLD_COUNT > 0
    __asm
    push ix
    ld ix, #_g_mag_elevators
    ld b, #LEVEL_SCAFFOLD_COUNT
sc_loop$:
    ld 4(ix), #0
    ld 9(ix), #0
    ld a, 7(ix)
    cp #40
    jr nc, sc_move$
    inc 7(ix)
    jp sc_next$
sc_move$:
    call _b5_y_row_ix
    ld e, a
    ld c, 6(ix)
    bit 7, 5(ix)
    jr z, sc_down$
    ld a, e
    cp #3
    jr c, sc_up_go$
    sub #3
    call _b5_is_solid
    jr nz, sc_up_go$
    ld 5(ix), #1
    ld 7(ix), #1
sc_up_go$:
    ld a, 2(ix)
    and #0x0f
    jr nz, sc_up_y$
    ld a, e
    or a
    jr z, sc_up_y$
    ld d, e
    dec e
    push bc
    ld a, c
    call _b5_scaff_copy
    pop bc
sc_up_y$:
    ld 4(ix), #-2
    ld l, 2(ix)
    ld h, 3(ix)
    dec hl
    dec hl
    jr sc_save_y$
sc_down$:
    ld a, e
    inc a
    call _b5_is_solid
    jr nz, sc_dn_go$
    ld 5(ix), #-1
    ld 7(ix), #1
    jr sc_next$
sc_dn_go$:
    ld a, 2(ix)
    and #0x0f
    cp #12
    jr nz, sc_dn_y$
    ld a, e
    cp #2
    jr c, sc_dn_y$
    ld d, e
    dec d
    dec d
    push bc
    ld a, c
    call _b5_scaff_copy
    pop bc
sc_dn_y$:
    ld 4(ix), #2
    ld l, 2(ix)
    ld h, 3(ix)
    inc hl
    inc hl
sc_save_y$:
    ld 2(ix), l
    ld 3(ix), h
sc_next$:
    ld de, #16
    add ix, de
    dec b
    jp nz, sc_loop$
    pop ix
    __endasm;
#elif LEVEL_ELEVATOR_COUNT == 0 && LEVEL_PRESS_COUNT > 0
    MovingElevator* e = &g_mag_elevators[MAG_ELEVATOR_COUNT];
    u8 bc = ((u8)g_cam_row < 25) ? 200 : (u8)((u8)(g_cam_x4 >> 1) - 9);
    for (i = 0; i < LEVEL_PRESS_COUNT; i++, e++) {
        u8 row, col;
        e->delta_y = 0;
        // L2 columns 65 and 71 share the union of both 38-column windows.
        // Freeze them together so backtracking preserves their relative phase.
        if (i < 2) {
            if ((u8)(71 - bc) >= 44) continue;
        } else if ((u8)(e->map_col - bc) >= 38) continue;
        if (e->wait < 40) { e->wait++; continue; }
        row = (u8)(e->y >> 4);
        col = e->map_col;
        if (e->direction < 0) {
            if (b5_tile_type(col, (u8)(row - 4)) == 10) {
                e->direction = 1; e->wait = 1;
            }
            e->delta_y = -2;
        } else {
            if (b5_tile_type(col, (u8)(row + 2)) == 10) {
                e->direction = -1; e->wait = 1; continue;
            }
            e->delta_y = 4;
        }
        if (((u8)e->y & 15) == 8) {
            u8 tr = (u8)(row - 1);
            u16 idx = ((u16)tr << 7) + col;
            u8 t0, t1;
            if (e->delta_y < 0) {
                t0 = MAP_PTR[idx + 1];
                t1 = MAP_PTR[idx + 2];
            } else {
                idx -= 128;
                t0 = MAP_PTR[idx];
                t1 = MAP_PTR[idx - 1];
            }
            b5_press_put(col, tr, t0);
            b5_press_put((u8)(col - 1), tr, t1);
        }
        e->y = (i16)(e->y + e->delta_y);
    }
#elif LEVEL_PRESS_COUNT == 0 && LEVEL_ELEVATOR_COUNT > 0
    MovingElevator* e = g_mag_elevators;
    for (i = 0; i < LEVEL_ELEVATOR_COUNT; i++, e++) {
        u8 row;
        e->delta_y = 0;
        e->frame = 0;
        if (e->wait < ELEVATOR_WAIT) { e->wait++; continue; }
        row = (u8)(e->y >> 4);
#if LEVEL_ID == 5
        if (e->direction < 0) {
            if (row >= 5 && b5_tile_type(e->map_col, (u8)(row - 5)) != 0) {
                e->direction = 1; e->wait = 1;
            }
            e->delta_y = -2;
        } else {
            if (b5_tile_type(e->map_col, (u8)(row + 1)) != 0) {
                e->direction = -1; e->wait = 1;
            }
            e->delta_y = 2;
        }
#else
        if (e->direction < 0) {
            if (row >= 4 && b5_tile_type(e->map_col, (u8)(row - 4)) == 10) {
                e->direction = 1; e->wait = 1; continue;
            }
            e->delta_y = -2;
        } else {
            u8 next_row = (u8)((e->y + 2) >> 4);
            if (b5_tile_type(e->map_col, (u8)(next_row + 1)) == 10) {
                e->direction = -1; e->wait = 1; continue;
            }
            e->delta_y = 2;
        }
#endif
        e->y = (i16)(e->y + e->delta_y);
    }
#endif

    bc_a = (u16)s_level_anim_spans;
    bc_b = LEVEL_ANIM_SPAN_COUNT;
    bc_c = (u16)s_anim_data;
    bc_d = (u16)s_anim_off;
    bc_e = (u16)s_anim_len;
    anim_tick_c5();

    if (g_popup_timer) {
        g_popup_timer--;
        s_popup_wy--;
#if LEVEL_HAS_WATER
        if (s_popup_idx == LEVEL_POPUP_COUNT) {
            s_popup_wy--;
            if (!(g_popup_timer & 3)) *((u8*)&s_popup_wx) ^= 2;
        }
#endif
    }
}

#if LEVEL_POPUP_COUNT > 0 || LEVEL_HAS_WATER
static void b5_spawn_popup(u8 idx, u8 timer) {
    s_popup_idx = idx;
    s_popup_wx = (i16)((s_px8 >> 3) & ~1);
    s_popup_wy = (i16)((s_py8 >> 3) - 8);
    g_popup_timer = timer;
}
#endif

static void b5_check_bonus_triggers(u8 col, u8 row, u8 crouch) {
    const u8* tp;
    u8 b6, idx;
    const LevelTriggerEntry* e;

    tp = b5_trig_ptr(col, row);
    if (!tp) return;
    b6 = tp[TP_B6];
    if (b6 == 255 && !crouch && !s_crouch_hold && row > 0) {
        row--;
        tp = b5_trig_ptr(col, row);
        if (!tp) return;
        b6 = tp[TP_B6];
    }
#if LEVEL_HAS_ACID
    if (b6 >= 2 && b6 <= 5) {
        static const i8 s_acid_vy[4] = { -112, -80, -40, -40 };
        static const i8 s_acid_vx[4] = {    0,  20,  44, -44 };
        u8 ai = (u8)(b6 - 2);
        bc_b = (u16)(i16)s_acid_vx[ai];
        acid_hurt((i16)s_acid_vy[ai]);
        return;
    }
#endif
    if (b6 >= 64) return;
    idx = s_b6_to_trig3[b6];
    if (idx == 0xFF) return;
    e = &s_level_trig3[idx];

    if (e->exit_flag) {
        if (g_has_instrument != (LEVEL_ID + 1) || g_level_complete) return;
        g_level_complete = 1;
        sfx_play(SFX_COMPLETE);
        if (s_carry_kind) carry_abort();
    }
    b5_set_tile(col, row, e->bg_tile);
#if LEVEL_POPUP_COUNT > 0
    if (e->kind == 12 && e->popup_or_chk < LEVEL_POPUP_COUNT) {
        b5_spawn_popup(e->popup_or_chk, 30);
    } else
#endif
    if (e->popup_or_chk && !g_checkpoint) {
        g_checkpoint = e->popup_or_chk;
    }
    if (e->add_vinyls) {
        u8 v = (u8)(g_vinyls_count + e->add_vinyls);
        if (v >= 100) { v = (u8)(v - 100); if (g_hearts_count < 5) g_hearts_count++; }
        g_vinyls_count = v;
        sfx_play(SFX_VINYL);
    }
    if (e->sub_vinyls) {
        g_vinyls_count = (g_vinyls_count > e->sub_vinyls) ? (u8)(g_vinyls_count - e->sub_vinyls) : 0;
        sfx_play(SFX_BAD);
    }
    if (e->add_heart && g_hearts_count < 5) {
        g_hearts_count++;
        sfx_play(SFX_POWERUP);
    }
    if (e->add_life && g_lives_count < 99) {
        g_lives_count++;
        sfx_play(SFX_POWERUP);
    }
    if (e->instrument && !g_has_instrument) {
        g_has_instrument = e->instrument;
        sfx_play(SFX_POWERUP);
    }
    if (e->special_anim == 21) {
        s_dance_timer = 52;
        sfx_play(SFX_BAD);
    }
}

#if LEVEL_SWITCH_COUNT > 0
static u8 s_switch_lock;

static u8 b5_switch_match(u8 b6) {
    u8 i;
    for (i = 0; i < LEVEL_SWITCH_COUNT; i++) {
        if (s_switch_b6[i] == b6) return (u8)(i + 1);
    }
    return 0;
}

static void b5_apply_switch(u8 idx) {
    u8 i = (u8)(idx - 1);
    const u8* p = s_switch_changes + s_switch_off[i];
    u8 n = s_switch_nc[i];
    while (n--) {
        b5_set_tile(p[0], p[1], p[2]);
        p += 3;
    }
}
#endif

static u8 b5_solid_ceil(u8 col, u8 row) {
    const u8* tp = b5_trig_ptr(col, row);
    u8 op = tp ? tp[2] : 255;
    return (op <= 3 || op == 20 || op == 21 || (op >= 27 && op <= 29));
}

void moving_bank_update(void) {
    u8 jump = (u8)bc_b;
    u8 crouch = (u8)bc_c;
    u8 grab = (u8)bc_d;
    u8 climbing = 0;
    u8 col, row, tt;

    b5_update_entities_and_spans();

    if (crouch) {
        s_crouch_hold = 1;
    } else if (s_crouch_hold) {
        u8 c1 = (u8)(((s_px8 >> 3) + 4) >> 3);
        u8 c2 = (u8)(((s_px8 >> 3) + 11) >> 3);
        u8 cy = (u8)(s_py8 >> 7);
        if (!b5_solid_ceil(c1, cy) && (c1 == c2 || !b5_solid_ceil(c2, cy))) {
            s_crouch_hold = 0;
        }
    }

#if LEVEL_ID == 5
    if (s_concert_counter) {
        if (s_concert_counter < 333) {
            s_concert_counter++;
        } else {
            g_level_complete = 1;
        }
        s_dance_timer = (u8)((s_concert_counter & 8) ? 8 : 1);
        s_vx = 0;
        bc_r = 0;
        g_belt_push = 0;
        return;
    }
#endif

    if (s_dance_timer || s_dying_timer) {
        if (s_dance_timer) s_dance_timer--;
        s_vx = 0;
        bc_r = 0;
        g_belt_push = 0;
        return;
    }

    col = (u8)(((s_px8 >> 3) + 8) >> 3);
    row = (u8)(((s_py8 >> 3) + PH - 1) >> 4);
#if LEVEL_HAS_PIPE
    {
        const u8* tp = b5_trig_ptr(col, row);
        u8 op = tp ? tp[2] : 255;
        if (op >= 17 && op <= 19 && s_vy < -2 * SUB) {
            s_vy = (i16)(s_vy - 3 * SUB);
            s_px8 = (i16)((s_px8 & ~63) +
                           (op == 17 ? 28 : (op == 18 ? 68 : -4)));
        }
    }
#endif
#if LEVEL_ID == 5
    {
        u8 frow = (u8)(((s_py8 >> 3) + PH) >> 4);
        const u8* tp = b5_trig_ptr(col, frow);
        u8 op = tp ? tp[2] : 255;
        g_on_ice = 0;
        if (op == 40 && s_on_ground) {
            i16 target_x = g_player_choice ? 816 : 768;
            i16 px = (i16)(s_px8 >> 3);
            if (px >= (i16)(target_x - 4) && px <= (i16)(target_x + 4)) {
                s_px8 = (i16)(target_x * SUB);
                s_concert_counter = 1;
                s_dance_timer = 1;
                s_vx = 0;
                if (s_carry_kind) carry_abort();
                mus_load_c5();
                bc_r = 0;
                g_belt_push = 0;
                return;
            }
        }
    }
#endif

    b5_check_bonus_triggers(col, row, crouch);

#if LEVEL_PRESS_COUNT > 0
    {
        u8 pi;
        i16 jx = (i16)(s_px8 >> 3);
        i16 jy = (i16)(s_py8 >> 3);
        i16 jtop = jy + ((crouch || s_crouch_hold) ? 18 : 4);
        MovingElevator* pe = &g_mag_elevators[MAG_ELEVATOR_COUNT];
        for (pi = 0; pi < LEVEL_PRESS_COUNT; pi++, pe++) {
            if (jx + 13 >= pe->center_x - PRESS_HALF_W &&
                jx + 3  <= pe->center_x + PRESS_HALF_W &&
                jy + 30 >= pe->y - PRESS_OBJECT_H &&
                jtop    <= pe->y) {
                bc_b = 0;
                acid_hurt(0);
                break;
            }
        }
    }
#endif

#if LEVEL_SWITCH_COUNT > 0
    {
        u8 sw = 0, b6 = 255;
        const u8* tp = b5_trig_ptr(col, row);
        if (tp) b6 = tp[TP_B6];
        sw = (b6 != 255) ? b5_switch_match(b6) : 0;
        if (!sw && row > 0) {
            tp = b5_trig_ptr(col, (u8)(row - 1));
            if (tp) b6 = tp[TP_B6];
            sw = (b6 != 255) ? b5_switch_match(b6) : 0;
        }
        if (sw) {
            if (!s_switch_lock) {
                b5_apply_switch(sw);
                s_switch_lock = 1;
            }
        } else {
            s_switch_lock = 0;
        }
    }
#endif

    tt = b5_tile_type(col, row);
#if LEVEL_HAS_WATER
    {
        u8 is_water = (tt >= 11 && tt <= 15);
        if (!is_water && s_climb_prev == 2) {
            u8 mid_tt = b5_tile_type(col, (u8)(((s_py8 >> 3) + 16) >> 4));
            if (mid_tt >= 11 && mid_tt <= 15) is_water = 1;
        }
        if (tt == 6 || tt == 7 || is_water) {
            if (tt == 6 || tt == 7) {
                if (s_climb_prev == 1 || jump ||
                    !(s_on_ground && b5_solid_ceil(col, (u8)(row + 1)))) {
                    if (tt == 7 && (jump || crouch)) {
                        s_px8 = (i16)((((u16)col << 3) - 4) * SUB);
                    }
                    climbing = 1;
                    s_climb_t6 = (tt == 6);
                    s_on_ground = 0;
                    if (s_carry_kind == 2 || s_carry_kind == 8) carry_abort();
                    s_vy = jump ? -16 : (crouch ? 16 : 0);
                    s_ground_elevator = -1;
                }
            } else {
                climbing = 2;
                s_climb_t6 = 0;
                s_on_ground = 0;
                s_crouch_hold = 1;
                if (s_carry_kind && !(s_carry_kind == 1 && s_carry_state)) carry_abort();
                if (jump) {
                    u8 cr = (u8)(((s_py8 >> 3) + 10) >> 4);
                    if (b5_tile_type(col, cr) >= 11 ||
                        (cr > 0 && b5_tile_type(col, (u8)(cr - 1)) >= 11)) {
                        s_vy = -16;
                    } else if (b5_solid_ceil(col, cr)) {
                        s_vy = 0;
                    } else if (b5_tile_type(col, (u8)(cr + 1)) >= 11) {
                        s_vy = 0;
                        s_py8 = (i16)((((cr + 1) << 4) - 8) * SUB);
                    } else {
                        s_vy = 8;
                    }
                } else if (crouch) {
                    s_vy = 16;
                } else {
                    s_vy = 8;
                }
                s_ground_elevator = -1;
                if (!g_popup_timer) {
                    b5_spawn_popup(LEVEL_POPUP_COUNT, 20);
                    s_popup_wx = (i16)((u16)col << 3);
                    s_popup_wy += 20;
                }
            }
        }
    }
#else
    if (tt == 6 || tt == 7) {
        if (s_climb_prev == 1 || jump ||
            !(s_on_ground && b5_solid_ceil(col, (u8)(row + 1)))) {
            if (tt == 7 && (jump || crouch)) {
                s_px8 = (i16)((((u16)col << 3) - 4) * SUB);
            }
            climbing = 1;
            s_climb_t6 = (tt == 6);
            s_on_ground = 0;
            if (s_carry_kind == 2 || s_carry_kind == 8) carry_abort();
            s_vy = jump ? -16 : (crouch ? 16 : 0);
            s_ground_elevator = -1;
        }
    }
#endif

#if LEVEL_HAS_BALLOON || LEVEL_HAS_UMBRELLA
    if (!s_carry_kind && !climbing &&
#if LEVEL_HAS_BALLOON && LEVEL_HAS_UMBRELLA
        (tt == 8 || tt == 9)
#elif LEVEL_HAS_BALLOON
        (tt == 8)
#else
        (tt == 9)
#endif
        ) {
        b5_world_reset_tile(col, row);
        if (row > 0) b5_world_reset_tile(col, (u8)(row - 1));
        s_carry_kind = (tt == 8) ? 2 : 8;
    }
#endif

    if (grab && !s_grab_prev && (!climbing || s_carry_kind == 1)) {
        if (s_carry_kind == 1 && !s_carry_state) {
            s_carry_x = (i16)(s_px8 + 4 * SUB);
            s_carry_y = (i16)(s_py8 - 5 * SUB);
            s_carry_vx = (g_face == 0) ? 64 : -64;
            s_carry_state = 1;
            sfx_play(SFX_THROW);
#if LEVEL_HAS_BALLOON
        } else if (s_carry_kind == 2) {
            if (!s_carry_state) {
                s_carry_x = s_px8;
                s_carry_y = s_py8;
                s_carry_state = 1;
                s_vy = 0;
            }
#endif
#if LEVEL_HAS_UMBRELLA
        } else if (s_carry_kind == 8) {
            s_carry_kind = 0;
#endif
        } else if (!s_carry_kind && s_on_ground) {
            u8 cr = row;
            if (b5_tile_type(col, cr) != 5 && row > 0) cr--;
            if (b5_tile_type(col, cr) == 5) {
                b5_world_reset_tile(col, cr);
                s_carry_kind = 1; s_carry_state = 0;
                s_anim_idx = 0; s_anim_timer = 0;
                sfx_play(SFX_GRAB);
            }
        }
    }
    s_grab_prev = grab;

#if LEVEL_HAS_CONVEYOR
    if (s_on_ground || s_vy > 0) {
        bc_a = (u8)(((s_px8 >> 3) + 3) >> 3);
        bc_b = col;
        bc_c = (u8)(((s_py8 >> 3) + PH) >> 4);
        moving_bank_push();
    } else {
        if (s_on_ground) g_on_ice = 0;
        bc_r = 0;
    }
    if (!s_on_ground) bc_r = 0;
    g_belt_push = bc_r;
#else
    g_on_ice = 0;
    g_belt_push = 0;
    bc_r = 0;
#endif
#if LEVEL_HAS_SLOPES
    // Rampes diagonals 1:1 DOS (level.c:1447-1470 + tiles.c:480-574 op 32..39)
#if LEVEL_ID == 3
    if ((!climbing || climbing == 2) && s_carry_kind == 0 && s_vy >= 0) {
#else
    if (!climbing && s_carry_kind == 0 && s_vy >= 0) {
#endif
        u8 fc = (u8)(((s_px8 >> 3) + 8) >> 3);
        u8 fr = (u8)(((s_py8 >> 3) + PH) >> 4);
        u8 stt = b5_tile_type(fc, fr);
        if (stt != 2 && stt != 3 && stt != 14 && stt != 15 && fr > 0) {
            fr--;
            stt = b5_tile_type(fc, fr);
        }
        if (stt == 2 || stt == 3 || stt == 14 || stt == 15) {
            const u8* stp;
            u8 sop;
            i16 target_y8;
            if ((stt == 3 || stt == 15) && fr > 0) {
                fr--;
            }
            stp = b5_trig_ptr(fc, fr);
            sop = stp ? stp[2] : 32;
            {
                u8 sub_x = (u8)((((s_px8 >> 3) + 8) & 7) << 1);
                i8 yoff = (sop == 34 || sop == 35 || sop == 38 || sop == 39)
                          ? (i8)sub_x
                          : (i8)(15 - sub_x);
                target_y8 = (i16)((((i16)fr << 4) + yoff - PH) * SUB);
            }
#if LEVEL_ID == 3
            if (climbing == 2) {
                if (stt >= 14 && s_py8 >= target_y8) {
                    s_py8 = target_y8;
                    s_vy = 0;
                }
            } else
#endif
            {
                s_py8 = target_y8;
                s_vy = 0;
                s_on_ground = 1;
                g_on_ice = 2;
                if (sop >= 32 && sop <= 35) {
                    if (sop <= 33) {
                        if (s_vx > -30) s_vx -= 2;
                        g_face = 1;
                    } else {
                        if (s_vx < 30) s_vx += 2;
                        g_face = 0;
                    }
                }
                if (jump && !s_jump_prev) {
                    s_vy = -96;
                    s_on_ground = 0;
                    g_on_ice = 0;
                    sfx_play(SFX_JUMP);
                }
            }
        }
    }
#endif
#if LEVEL_ID == 1
    // Xemeneia / Canonada de transport de la factoria (1:1 DOS tiles.c:72-117 trigger_func_op3 / op2)
    {
        static u8 s_chimney_scroll = 0;
        i16 jx = s_px8 >> 3;
        i16 jy = s_py8 >> 3;
        u8 jcol = (u8)((jx + 4) >> 3);
        u8 jrow = (u8)((jy + PH) >> 4);
        static u8 s_pipe_look = 0;
        if (jx >= 680 && jx <= 740 && jy >= 896 && jy <= 924) {
            s_pipe_look = 1;
            s_scrolling_locked = 1;
            if (g_cam_row > 98) g_cam_row -= 2;
        } else if (s_pipe_look) {
            s_pipe_look = 0;
            s_scrolling_locked = 0;
        }
        if (jx < 80 * 8) s_chimney_scroll = 0;

        if (s_chimney_scroll) {
            climbing = 3; // Oculta sprite mentre l'scroll arriba a (101, 70)
            s_on_ground = 1;
            s_vx = 0;
            s_vy = 0;
            // Quan la càmera ja ha centrat la sortida de la canonada (col 101, row 70),
            // DOS switch_player_scrolling_flag passa a 0 i trigger_func_op2 dóna unk1C = 5
            if (g_cam_x4 >= 179 && g_cam_row >= 122) {
                s_chimney_scroll = 0;
                climbing = 0;
                s_climb_prev = 0;
                g_face = 0;
                s_vx = 30;
                g_belt_push = 20;
            }
        } else if (jcol >= 38 && jcol <= 39 && jrow >= 5 && jrow <= 8 && s_vy >= 0) {
            // Centrar dins el tub i ocultar sprite només entrar per la boca (row >= 5)
            s_px8 = (i16)((38 * 8) * SUB);
            s_vx = 0;
            s_vy = 16;
            s_py8 += 16;
            s_on_ground = 0;
            climbing = 3;
            if (jrow >= 8) {
                // trigger_func_op3 (tiles.c:97-117):
                if (g_has_instrument == 2) {
                    // Teletransport a (101, 70) i inici de switch_player_scrolling_flag = 1
                    s_px8 = (i16)((101 * 8 - 4) * SUB);
                    s_py8 = (i16)((71 * 16 - PH) * SUB);
                    s_vy = 0;
                    s_on_ground = 1;
                    s_chimney_scroll = 1;
                } else {
                    // Sense l'instrument: yfriction = 15 (rebot cap amunt fora de la xemeneia!)
                    s_vy = -120;
                    s_on_ground = 0;
                    climbing = 0;
                    sfx_play(SFX_SPRING);
                }
            }
        }
    }
#endif
#if LEVEL_ID == 3
    // Tuberies bidireccionals de les clavegueres (1:1 DOS tiles.c:119-266 op 4..13)
    {
        i16 jx = s_px8 >> 3;
        i16 jy = s_py8 >> 3;
        u8 pcol = (u8)((jx + 5) >> 3);
        u8 prow = (u8)((jy + (s_on_ground ? PH : (PH - 1))) >> 4);
        const u8* tp;
        u8 op;
        if (s_vy < 0 || s_pipe_ud == 2) {
            u8 pr = (u8)((jy + (PH - 1)) >> 4);
            prow = (pr >= 2) ? (u8)(pr - 2) : 0;
        }
        tp = b5_trig_ptr(pcol, prow);
        op = tp ? tp[2] : 255;

        if (op == 4) {
            if (s_pipe_ud == 0) {
                if (s_vy >= 0) {
                    s_pipe_ud = 0; s_pipe_lr = 0; s_pipe_st = 8;
                }
            } else {
                s_pipe_ud = 0; s_pipe_lr = 0; s_pipe_st = 0;
                // 1:1 DOS tiles.c:130 (yvelocity=-8 + yfriction=8 -> primer pas -16 px/f; +GRAV=16 -> -144)
                s_vy = -144;
                s_on_ground = 0;
                climbing = 0;
                sfx_play(SFX_SPRING);
            }
        } else if (op == 6) {
            if (s_pipe_st == 0) {
                s_pipe_ud = 2; s_pipe_lr = 0; s_pipe_st = 7;
            } else if (s_pipe_st != 7) {
                s_pipe_ud = 0; s_pipe_lr = 0; s_pipe_st = 0;
                climbing = 0;
            }
        } else if (s_pipe_st != 0) {
            if (op == 7) {
                if (s_pipe_st == 2 || s_pipe_st == 7) s_pipe_ud = 2;
                s_pipe_st = 1;
            } else if (op == 8) {
                if (s_pipe_st == 1 || s_pipe_st == 5 || s_pipe_st == 6 || s_pipe_st == 8) s_pipe_lr = 1;
                else if (s_pipe_st == 3 || s_pipe_st == 4) s_pipe_ud = 2;
            } else if (op == 9 || op == 10) {
                s_pipe_st = 3; s_pipe_ud = 0;
            } else if (op == 11) {
                if (s_pipe_st == 1) s_pipe_lr = 2;
                else if (s_pipe_st == 3) s_pipe_ud = 2;
                s_pipe_st = 4;
            } else if (op == 12) {
                if (s_pipe_st == 1) { s_pipe_lr = 1; s_pipe_ud = 2; }
                else if (s_pipe_st == 3 || s_pipe_st == 6) { s_pipe_ud = 1; s_pipe_lr = 0; }
                s_pipe_st = 5;
            } else if (op == 13) {
                if (s_pipe_st == 1) { s_pipe_lr = 2; s_pipe_ud = 2; }
                else if (s_pipe_st == 3) { s_pipe_ud = 1; }
                s_pipe_st = 6;
            }
        }

        if (s_pipe_st != 0) {
            climbing = 4;
            s_crouch_hold = 0;
            g_belt_push = 0;
            if (s_pipe_ud == 2) {
                s_vy = -72;
                s_on_ground = 0;
            } else if (!s_on_ground) {
                s_vy = (i16)(s_vy + 16);
                if (s_vy > 96) s_vy = 96;
            } else {
                s_vy = 0;
            }
            s_vx = (s_pipe_lr == 1) ? 56 : ((s_pipe_lr == 2) ? -56 : 0);
        }
    }
#endif

    s_climb_prev = climbing;
}

#if LEVEL_ID == 4
#if LEVEL_ANIM_SPAN_COUNT != 18
#error "Actualizar contador djnz en moving_bank_conveyor L5"
#endif
void moving_bank_conveyor(void) __naked {
    __asm
        xor     a
        ld      (_g_grate_enable), a
        ld      a, (_bc_a)
        cp      #2
        ret     nc
        ld      hl, #_s_page_conveyor_phase
        add     a, l
        ld      l, a
        jr      nc, 00001$
        inc     h
00001$: ld      a, (_s_conveyor_phase)
        cp      (hl)
        ret     z
        ld      (hl), a
        push    ix
        ld      hl, (_g_cam_x4)
        srl     h
        rr      l
        ld      d, l
        ld      hl, (_g_cam_x4)
        ld      bc, #39
        add     hl, bc
        srl     h
        rr      l
        ld      e, l
        ld      ix, #_s_level_anim_spans
        ld      b, #18
00002$: ld      a, 1(ix)
        cp      d
        jr      c, 00003$
        ld      c, a
        ld      a, e
        cp      c
        jr      c, 00003$
        ld      l, 0(ix)
        ld      h, #0
        add     hl, hl
        inc     hl
        push    de
        ld      de, (_g_cam_row)
        or      a
        sbc     hl, de
        pop     de
        ld      a, h
        or      a
        jr      nz, 00003$
        ld      a, l
        cp      #21
        jr      nc, 00003$
        push    bc
        push    de
        push    ix
        ld      e, 3(ix)
        ld      d, #0
        ld      hl, #_s_anim_off
        add     hl, de
        ld      b, (hl)
        ld      hl, #_s_anim_pos
        add     hl, de
        ld      a, (hl)
        add     a, b
        ld      e, a
        ld      hl, #_s_anim_data
        add     hl, de
        ld      e, (hl)
        ld      d, #1
        ld      h, 0(ix)
        ld      l, c
        ld      a, #1
        ld      (_g_spr_tile_stomp), a
        call    _render_span_world
        pop     ix
        pop     de
        pop     bc
00003$: inc     ix
        inc     ix
        inc     ix
        inc     ix
        djnz    00002$
        pop     ix
        ret
    __endasm;
}
#else
// Només el dibuix pot ometre trams. anim_tick_c5 manté el mapa sencer.
static void draw_anim_spans(void) __naked {
    __asm
        ; Primera fila = cam / 2. Final exclusiu = (cam + 19) / 2 + 1.
        ld      a, (_g_cam_row)
        srl     a
        cp      #LEVEL_MAP_H
        ret     nc
        ld      hl, #_s_anim_first
        ld      e, a
        ld      d, #0
        add     hl, de
        ld      c, (hl)
        ld      a, (_g_cam_row)
        add     a, #19
        srl     a
        inc     a
        cp      #LEVEL_MAP_H
        jr      c, 00901$
        ld      a, #LEVEL_MAP_H
00901$: ld      e, a
        ld      hl, #_s_anim_first
        add     hl, de
        ld      a, (hl)
        sub     c
        ret     z
        ld      b, a
        ; D = ultima columna, E = primera (mapa de 128 columnes).
        ld      hl, (_g_cam_x4)
        ld      a, l
        srl     a
        ld      e, a
        ld      a, l
        add     a, #39
        rra
        ld      d, a
        ld      l, c
        ld      h, #0
        add     hl, hl
        add     hl, hl
        push    de
        ld      de, #_s_level_anim_spans
        add     hl, de
        pop     de
        ; AnimSpan: fila, columna inicial, columna final, sequencia.
00902$: inc     hl
#if LEVEL_ID == 3
        ld      a, d
        cp      (hl)
        inc     hl
        jr      c, 00903$
        ld      a, (hl)
        cp      e
        jr      c, 00903$
#else
        ; Als altres nivells cal avaluar el flag del jugador abans
        ; de descartar intervals buits, com al bucle C original.
        inc     hl
        ld      a, (hl)
#endif
        push    bc
        push    de
        push    hl
        call    00904$
        pop     hl
        pop     de
        pop     bc
00903$: inc     hl
        inc     hl
        djnz    00902$
        ret

        ; Retalla a la finestra: C = inici, B = final.
00904$: cp      d
        jr      c, 00905$
        ld      a, d
00905$: ld      b, a
        dec     hl
        ld      a, (hl)
        cp      e
        jr      nc, 00906$
        ld      a, e
00906$: ld      c, a
        dec     hl
        ld      d, (hl)
        inc     hl
        inc     hl
        inc     hl
        ld      e, (hl)
        push    de
        push    bc
        ; Compara el tile actual amb el previ, inclos el retorn a fase 0.
        ld      d, #0
        ld      hl, #_s_anim_pos
        add     hl, de
        ld      b, (hl)
        ld      a, b
        or      a
        jr      nz, 00907$
        ld      hl, #_s_anim_len
        add     hl, de
        ld      a, (hl)
00907$: dec     a
        ld      c, a
        ld      hl, #_s_anim_off
        add     hl, de
        ld      a, (hl)
        ld      e, a
        ld      hl, #_s_anim_data
        add     hl, de
        ld      e, b
        push    hl
        add     hl, de
        ld      a, (hl)
        pop     hl
        ld      e, c
        add     hl, de
        cp      (hl)
        pop     bc
        pop     de
        ret     z
        ld      e, a
        ; Mateixa interseccio amb el jugador que al bucle C (aritmetica u8).
        ld      a, (_g_cam_row)
        ld      l, a
        ld      a, d
        add     a, a
        sub     l
        add     a, a
        add     a, a
        add     a, a
        ld      h, a
        add     a, #16
        ld      l, a
        ld      a, (_s_mn_dsy)
        cp      l
        jr      nc, 00908$
        add     a, #30
        cp      h
        jr      c, 00908$
        jr      z, 00908$
        ld      a, (_g_cam_x4)
        ld      l, a
        ld      a, b
        inc     a
        add     a, a
        sub     l
        ld      h, a
        ld      a, (_s_mn_dsx)
        cp      h
        jr      nc, 00908$
        add     a, #8
        ld      h, a
        ld      a, c
        add     a, a
        sub     l
        cp      h
        jr      nc, 00908$
        ld      a, #1
        ld      (_g_spr_tile_stomp), a
00908$: ld      h, d
        ld      l, c
        ld      a, b
        sub     c
#if LEVEL_ID != 3
        ret     c
#endif
        inc     a
        ld      d, a
        jp      _render_span_world
    __endasm;
}

void moving_bank_conveyor(void) {
    u8 page = (u8)bc_a;
    if (page < 2 && s_page_conveyor_phase[page] != s_conveyor_phase) {
        s_page_conveyor_phase[page] = s_conveyor_phase;
        draw_anim_spans();
    }

#if LEVEL_HAS_BALLOON
    if (s_carry_kind == 2) {
        if (s_carry_state == 1) {
            s_carry_y = (i16)(s_carry_y - 32);
        }
        {
            u16 cur_px = (u16)((s_carry_state ? s_carry_x : s_px8) >> 3);
            i16 cur_py = (i16)((s_carry_state ? s_carry_y : s_py8) >> 3);
            i16 b_top = (i16)(cur_py - 28);
            u8 bcol = (u8)((cur_px + 8) >> 3);
            u8 brow = (b_top > 0) ? (u8)(b_top >> 4) : 0;
            const u8* tp = b5_trig_ptr(bcol, brow);
            if (b_top <= 16 || (tp && (tp[2] == 20 || tp[2] == 21 || tp[2] == 27 || tp[2] == 28))) {
                s_carry_kind = 0;
                s_carry_state = 0;
                s_vy = 0;
            }
        }
    }
#endif

#if LEVEL_ID == 0
    {
        u8 r = (u8)(((s_py8 >> 3) + 16) >> 4);
        if ((r >= 39 && r <= 41) || (r >= 45 && r <= 47)) {
            u16 max_x = (r <= 41) ? 640u : 504u;
            i16 px_even = (i16)((u16)(s_px8 >> 3) & (u16)~1u);
            i16 lb = (i16)(392 - px_even) >> 1;
            i16 rb = (i16)((i16)max_x - px_even) >> 1;
            if (lb < 0) lb = 0; else if (lb > 8) lb = 8;
            if (rb < 0) rb = 0; else if (rb > 8) rb = 8;
            if (lb < rb) {
                g_grate_enable = 1;
                g_grate_left = (u8)lb;
                g_grate_right = (u8)rb;
                g_grate_phase_x = (u8)((px_even >> 1) & 1);
                g_grate_base_y = (u8)((s_py8 >> 3) & 7);
            } else {
                g_grate_enable = 0;
            }
        } else {
            g_grate_enable = 0;
        }
    }
#else
    g_grate_enable = 0;
#endif

#if LEVEL_POPUP_COUNT > 0 || LEVEL_HAS_WATER
    if (g_popup_timer && page <= 1) {
#if LEVEL_HAS_WATER
        if (s_popup_idx == LEVEL_POPUP_COUNT &&
            b5_tile_type((u8)((u16)s_popup_wx >> 3), (u8)((u16)s_popup_wy >> 4)) < 11) {
            g_popup_timer = 0;
            return;
        }
#endif
        u16 rx = (u16)(s_popup_wx - (g_cam_x4 << 2));
        u16 ry = (u16)(s_popup_wy - (g_cam_row << 3));
        if (rx <= 148 && ry <= 155) {
            g_moving_dst = (u16)ring_address(page, s_popup_wx, s_popup_wy);
            s_popup_dst[page] = g_moving_dst;
            g_moving_background = (u16)s_popup_bg[page];
            g_moving_sprite = (u16)s_popup_sprites[s_popup_idx];
            g_moving_span = 6;
            g_moving_rows = 5;
            g_moving_spr_skip = 0;
            moving_blit_box();
            g_popup_drawn[page] = 1;
        }
    }
#endif
}

#endif // LEVEL_ID == 4
