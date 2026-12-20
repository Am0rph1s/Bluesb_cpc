#ifndef MUS_H
#define MUS_H

#include "cpctelera.h"

// ============================================================
// mus.h - Musica AT3 AKG (banc C1: player + canco a l'slot).
// Stubs centrals (engine/mus.s): paginen C1, criden, restauren.
// _akg_init/_akg_play/_akg_stop son EQU del mapa de musica (mus_ext.s).
// init/stop: context EI (fan DI/EI). play: ISR-ONLY (la ISR ja es DI).
// ============================================================

#define MUS_BANK 0xC1
#define MUS_SONG_SLOT 0x5000

// HOLD musica ISR (byte a _DATA, isr.s): 1 = no fer Play (motor en
// lectura C1, o mute manual del caller en lectures C0/4/5/7: l'AKG
// reprendria el so al tick seguent del mus_stop). El motor hi escriu
// via EQU (fdc_hold.s, simetric C1); la ISR el llegeix.
extern volatile u8 g_mus_hold;

void mus_init(void); // (re)inicia la canco actual de l'slot (subsongo 0)
void mus_play(void); // ISR-ONLY: avanca 1 tick (la ISR el crida a 50 Hz)
void mus_stop(void); // silencia AY (posicio intacta: la ISR repren on era)
void mus_load_c5(void); // copia song_intro de C5:0x7000 a C1:0x5000 i reinicia AKG

#ifndef SFX_JUMP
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
#endif

#ifdef PLUS_BUILD
#include "plus_asic.h"
#define sfx_play(id) plus_sfx_play(id)
#else
extern volatile u8 g_sfx_req;
#define sfx_play(id) (g_sfx_req = (u8)((id) + 1))
#endif

#endif // MUS_H
