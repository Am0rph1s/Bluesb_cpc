#ifndef DISK_TABLES_H
#define DISK_TABLES_H
#include "fdc.h"

#define CRC_FDC 0x1F01

static const u8 g_front_chs[12] = {
    0x04,0xC7,0x04,0xC8,0x04,0xC9,0x05,0xC1,0x05,0xC2,0x05,0xC3,
};
static const DiskFileDesc g_file_front = { 2608, 6, g_front_chs };
#define CRC_FRONT 0x57EB

#define CRC_FSPLASH 0xDBC8

#define CRC_MUSBANK 0x2311

#define CRC_FSELECT 0x0C41

#define CRC_FMAP 0xD62D

static const u8 g_jake_chs[16] = {
    0x0D,0xC6,0x0D,0xC7,0x0D,0xC8,0x0D,0xC9,0x0E,0xC1,0x0E,0xC2,
    0x0E,0xC3,0x0E,0xC4,
};
static const DiskFileDesc g_file_jake = { 3076, 8, g_jake_chs };
#define CRC_JAKE 0x119E

static const u8 g_elwood_chs[12] = {
    0x0E,0xC5,0x0E,0xC6,0x0E,0xC7,0x0E,0xC8,0x0E,0xC9,0x0F,0xC1,
};
static const DiskFileDesc g_file_elwood = { 2894, 6, g_elwood_chs };
#define CRC_ELWOOD 0x8293

#define CRC_L1WORLD 0x5E0C

#define CRC_L1ENEMI 0x79F2

#define CRC_L2WORLD 0x32B1

#define CRC_L2ENEMI 0x7E01

#define CRC_L3WORLD 0x260D

#define CRC_L3ENEMI 0x9FCC

#define CRC_L3C1 0x81DC

#define CRC_L4WORLD 0x834B

#define CRC_L4ENEMI 0xD447

#define CRC_L5WORLD 0x9696

#define CRC_L5ENEMI 0xF196

#define CRC_L5C1 0x659B

#define CRC_L6WORLD 0x26E2

#define CRC_L6ENEMI 0x9411

#endif
