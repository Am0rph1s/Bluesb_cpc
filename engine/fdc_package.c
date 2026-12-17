#include "fdc.h"

// Resolts pel build a adreces del resident. Aquest mòdul només s'enllaça
// al FDC persistent, mai al starter ni al GAME resident.
extern u8 bank_set(u8 bank_val);
extern void bank_restore(u8 prev_bank);
extern void zx0_decompress(const void* src, void* dst);
extern u16 fdc_crc16(const u8* p, u16 len);
u8 fdc_unpack_package(const u8* pak, u16 data_len, u16 crc, u8* out_flags) {
    // El loader s'executa al C6: mantenim tambe el paquet al C6, fora del
    // codi FDC (0x8000..0x8611). 0x8700..0xBE80 cap el paquet maxim de
    // 28 sectors sense tocar C000 ni la VRAM/central.
    u8 i, prev;
    const u8* d;
    u16 dst, off, len;

    if (fdc_crc16(pak, data_len) != crc || pak[0] != 0x42 || pak[1] != 1) return 0;
    if (out_flags) *out_flags = pak[3];

    for (i = 0; i < pak[6]; i++) {
        d = pak + 16 + (u16)i * 8;
        dst = (u16)d[2] | ((u16)d[3] << 8);
        off = (u16)d[4] | ((u16)d[5] << 8);
        len = (u16)d[6] | ((u16)d[7] << 8);
        prev = bank_set(d[0]);
        if (d[1] & 1) zx0_decompress(pak + off, (void*)dst);
        else {
            u8* out = (u8*)dst;
            const u8* in = pak + off;
            while (len--) *out++ = *in++;
        }
        bank_restore(prev);
    }
    return 1;
}
