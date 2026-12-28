#ifndef DISK_TABLES_H
#define DISK_TABLES_H
#include "fdc.h"

#define CRC_FDC 0x8194

static const u8 g_front_chs[12] = {
    0x04,0xC9,0x05,0xC1,0x05,0xC2,0x05,0xC3,0x05,0xC4,0x05,0xC5,
};
static const DiskFileDesc g_file_front = { 2608, 6, g_front_chs };
#define CRC_FRONT 0x29FA

#define CRC_FSPLASH 0x40CF

#define CRC_MUSBANK 0xEA76

#define CRC_FSELECT 0x0C41

#define CRC_FMAP 0xD62D

static const u8 g_jake_chs[12] = {
    0x0D,0xC8,0x0D,0xC9,0x0E,0xC1,0x0E,0xC2,0x0E,0xC3,0x0E,0xC4,
};
static const DiskFileDesc g_file_jake = { 2842, 6, g_jake_chs };
#define CRC_JAKE 0xD777

static const u8 g_elwood_chs[12] = {
    0x0E,0xC5,0x0E,0xC6,0x0E,0xC7,0x0E,0xC8,0x0E,0xC9,0x0F,0xC1,
};
static const DiskFileDesc g_file_elwood = { 2894, 6, g_elwood_chs };
#define CRC_ELWOOD 0x8293

#define CRC_L1WORLD 0xC98F

#define CRC_L1ENEMI 0xF110

#define CRC_L2WORLD 0x55B3

#define CRC_L2ENEMI 0x7E01

#define CRC_L3WORLD 0xF8D2

#define CRC_L3ENEMI 0x9FCC

#define CRC_L3C1 0x20C8

#define CRC_L4WORLD 0x2BE4

#define CRC_L4ENEMI 0xD447

#define CRC_L5WORLD 0x0788

#define CRC_L5ENEMI 0xF196

#define CRC_L5C1 0x67F5

#define CRC_L6WORLD 0x3533

#define CRC_L6ENEMI 0x9411

#endif
