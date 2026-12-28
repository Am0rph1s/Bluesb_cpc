#include "fdc.h"
#include "starter_tables.h"
#include "boot_vinyl.h"

// Stub local: cap crida del starter la necessita (l'enllaç resident la pren
// de cpc_hardware.s); evita arrossegar tot el hardware al starter.
void cpct_setPALColour(u8 pen, u8 hw) { (void)pen; (void)hw; }

// starter.c - Carregador inicial (~2.5 KB a 0x3000 -> reubicat a 0x8000).
//
// El firmware només carrega el starter (5-6 sectors: poques probabilitats
// de lectura espatllada). El starter es copia a VRAM oculta 0x8000 (s_start PIC),
// mostra "LOADING..." + vinil rotant a la cantonada inferior dreta de la
// pantalla visible (0xC000..0xFFFF), carrega GAME.BIN + FDC.BIN + FRONT.BIN
// amb el carregador FDC determinista i salta al joc.

void s_start(void);
extern volatile u8 g_boot_spin; // resident Banc 0 (resolt per obj/fdc_hold.rel)

// Banc a paginar per a la pagina de CRC (el motor restaura 0xC0 en sortir;
// cal re-paginar el banc desti per a verificar-hi a sobre).
u8 g_st_bank;
static void s_bank_apply(void) {
    __asm
        push    bc
        ld      bc, #0x7F00
        ld      a, (_g_st_bank)
        out     (c), a
        pop     bc
    __endasm;
}

static u16 s_crc16(const u8* p, u16 len) {
    u16 crc = 0xFFFF;
    while (len--) {
        u8 i;
        crc ^= (u16)(*p++) << 8;
        for (i = 0; i < 8; i++)
            crc = (crc & 0x8000) ? (u16)((crc << 1) ^ 0x1021) : (u16)(crc << 1);
    }
    return crc;
}

static void s_border_fail(void) {
    // Vermell només en cas d'error fatal de lectura/CRC.
    __asm
        ld      bc, #0x7F00
        ld      a, #0x10
        out     (c), a
        ld      a, #0x4C
        out     (c), a
    __endasm;
}

// Rutina PIC copiada a 0xBF90 (max 112 B, fins 0xBFFF) que fa girar el vinil
// a cada 2n sector llegit pel FDC (0xBE0F = comptador de fase 0..11).
static void s_spin_blob(void) __naked {
    __asm
_s_spin_start::
        push    bc
        push    de
        push    hl
        ld      a, (0xBE0F)
        inc     a
        cp      #12
        jr      c, 1$
        xor     a
1$:     ld      (0xBE0F), a
        rra
        jr      c, 4$
        and     #0x07
        rrca
        rrca
        ld      c, a
        and     #0xC0
        add     a, #0x10
        ld      l, a
        ld      a, c
        and     #0x03
        add     a, #0xBE
        ld      h, a
        ld      de, #0xC728
        ld      bc, #0x08FF
2$:     push    de
        ldi
        ldi
        ldi
        ldi
        pop     de
        ld      a, d
        add     a, #0x08
        ld      d, a
        djnz    2$
        ld      de, #0xC778
        ld      bc, #0x08FF
3$:     push    de
        ldi
        ldi
        ldi
        ldi
        pop     de
        ld      a, d
        add     a, #0x08
        ld      d, a
        djnz    3$
4$:     pop     hl
        pop     de
        pop     bc
        ret
_s_spin_end::
    __endasm;
}

extern const u8 s_spin_start[];
extern const u8 s_spin_end[];

// Dibuixa "LOADING..." en pen 1 (blanc 0x4B) a y=181..187, bytes 46..69.
static const u8 s_glyphs[8][7] = {
    { 8, 8, 8, 8, 8, 8, 14 }, // 0: L
    { 6, 9, 9, 9, 9, 9,  6 }, // 1: O
    { 6, 9, 9,15, 9, 9,  9 }, // 2: A
    {14, 9, 9, 9, 9, 9, 14 }, // 3: D
    {14, 4, 4, 4, 4, 4, 14 }, // 4: I
    { 9,13,15,11, 9, 9,  9 }, // 5: N
    { 7, 8, 8,11, 9, 9,  7 }, // 6: G
    { 0, 0, 0, 0, 0, 0,  8 }, // 7: .
};

static u8 s_px2_pen1(u8 pair) {
    u8 b = 0;
    if (pair & 2) b |= 0x80;
    if (pair & 1) b |= 0x40;
    return b;
}

static void s_draw_loading_text(void) {
    static const u8 msg[10] = { 0, 1, 2, 3, 4, 5, 6, 7, 7, 7 };
    u8 i, r;
    u8 xb = 46;
    for (i = 0; i < 10; i++) {
        u8 g = msg[i];
        for (r = 0; r < 7; r++) {
            u8 y = (u8)(181 + r);
            u16 addr = (u16)(0xC000u + (u16)(y >> 3) * 80u + (u16)(y & 7) * 0x0800u + xb);
            u8 bits = s_glyphs[g][r];
            *(volatile u8*)addr = s_px2_pen1((u8)(bits >> 2));
            if (g != 7) {
                *(volatile u8*)(addr + 1) = s_px2_pen1((u8)(bits & 3));
            }
        }
        xb += (g == 7) ? 1 : 3;
    }
}

static void s_init_loading_ui(void) {
    u16 i;
    u8* v = (u8*)0xC000;
    const u8* src;
    u8* dst;
    u16 spin_len = (u16)(s_spin_end - s_spin_start);

    // Netejar pantalla visible 0xC000..0xFFFF
    for (i = 0; i < 16384; i++) v[i] = 0;

    // CRTC: 25 files visibles, base 0x3000 (0xC000)
    __asm
        ld      bc, #0xBC0D
        out     (c), c
        xor     a
        ld      b, #0xBD
        out     (c), a
        ld      bc, #0xBC0C
        out     (c), c
        ld      a, #0x30
        ld      b, #0xBD
        out     (c), a
        ld      bc, #0xBC06
        out     (c), c
        ld      bc, #0xBD19
        out     (c), c
    __endasm;

    // Copiar 6 frames del vinil a 0xBE10..0xBF8F i rutina spinner a 0xBF90
    dst = (u8*)0xBE10;
    for (i = 0; i < 384; i++) dst[i] = s_boot_vinyl[i];
    src = s_spin_start;
    dst = (u8*)0xBF90;
    for (i = 0; i < spin_len; i++) dst[i] = src[i];

    // Dibuixar "LOADING..." i el frame inicial del vinil
    s_draw_loading_text();
    *(volatile u8*)0xBE0F = 11;
    ((void(*)(void))0xBF90)();
    g_boot_spin = 1;

    // Paleta de carrega: border 0x54, pen 0=negre, 1=blanc, 2=gris, 3=blau clar, 4=blau fosc
    __asm
        ld      bc, #0x7F00
        ld      a, #0x10
        out     (c), a
        ld      a, #0x54
        out     (c), a
        xor     a
        out     (c), a
        ld      a, #0x54
        out     (c), a
        ld      a, #1
        out     (c), a
        ld      a, #0x4B
        out     (c), a
        ld      a, #2
        out     (c), a
        ld      a, #0x40
        out     (c), a
        ld      a, #3
        out     (c), a
        ld      a, #0x5F
        out     (c), a
        ld      a, #4
        out     (c), a
        ld      a, #0x44
        out     (c), a
    __endasm;
}

static u8 s_load_one(const DiskFileDesc* f, u8 bank, void* addr, u16 len, u16 crc) {
    u8 tries = 3;
    while (tries--) {
        // Home 0xC0: l'starter corre a 0x8000 (mai paginat).
        if (fdc_load_file(0xC0, f, bank, addr)) {
            if (crc == 0) return 1;
            // Verificar amb el banc desti paginat (el motor el restaura en sortir).
            g_st_bank = bank; s_bank_apply();
            if (s_crc16((const u8*)addr, len) == crc) {
                g_st_bank = 0xC0; s_bank_apply();
                return 1;
            }
            g_st_bank = 0xC0; s_bank_apply();
        }
    }
    return 0;
}

void s_main(void) {
    s_init_loading_ui();
    fdc_set_stay_on(1); // Mantenir motor en marxa durant les carregues de boot
    // 1. GAME resident
    if (!s_load_one(&g_file_game, 0xC0, (void*)0x0100, GAME_LEN, GAME_CRC)) {
        s_border_fail();
        while (1) { }
    }
    g_boot_spin = 1; // GAME.BIN acaba de sobreescriure _INITIALIZED amb zeros; reactivar per FDC/FRONT
    // 2. Banc FDC (motor de disc de la sessio)
    if (!s_load_one(&g_file_fdc, 0xC6, (void*)0x7000, FDC_LEN - 128, CRC_FDC)) {
        s_border_fail();
        while (1) { }
    }
    // 3. FRONT banked (overlay C4:0x4000)
    if (!s_load_one(&g_file_front, 0xC4, (void*)0x4000, FRONT_LEN - 128, CRC_FRONT)) {
        s_border_fail();
        while (1) { }
    }
    fdc_motor_off();
    ((void(*)(void))GAME_START)();
    while (1) { }
}

void s_start(void) {
    // PIC: aquest bloc s'enllaça per a 0x8000 però el firmware l'executa
    // a 0x3000. Només fa servir LD imm + LDIR + JP absolut: segur a totes
    // dues adreces. Copia la finestra sencera a 0x8000 (VRAM oculta) i salta
    // a _s_main reubicat, deixant 0xC000..0xFFFF net per a la pantalla de càrrega.
    __asm
        di                      ; la ROM marxa: cap interrupcio de firmware
        ld      a, #0xC9
        ld      (0x0038), a     ; stub RET a RST 0x38 (IM1)
        ;; Netejar area de treball FDC (0xBE00..0xBE0F)
        ld      hl, #0xBE00
        ld      de, #0xBE01
        ld      bc, #15
        ld      (hl), #0
        ldir
        ld      a, #0x80
        ld      (0xBE0A), a     ; LED-ink SILENCIOS
        ld      a, #0xFF
        ld      (0xBE0D), a     ; NAU_FDC_HEAD_TRACK = 0xFF
        ld      bc, #0x7F8C
        out     (c), c          ; RMR: Mode 0 + ROMs OFF (RAM a tot arreu)
        ld      bc, #0x7F00
        ld      a, #0x10
        out     (c), a
        ld      a, #0x54
        out     (c), a          ; Border negre net des del principi
        ld      d, #0           ; Totes les 16 tintes a negre abans de netejar VRAM
00020$: ld      bc, #0x7F00
        ld      a, d
        out     (c), a
        ld      a, #0x54
        out     (c), a
        inc     d
        ld      a, d
        cp      #16
        jr      nz, 00020$
        ld      sp, #0x3FFE
        ld      hl, #0x3000
        ld      de, #0x8000
        ld      bc, #0x0B00
        ldir
        xor     a
        ld      (MUS_HOLD_ADDR), a ; HOLD musica ISR = 0 (post-LDIR: 0x382E pot caure dins STARTER!)
        jp      _s_main
    __endasm;
}
