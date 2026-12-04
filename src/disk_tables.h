#ifndef DISK_TABLES_H
#define DISK_TABLES_H
#include "fdc.h"

#define CRC_FDC 0x4B66

static const u8 g_front_chs[12] = {
    0x04,0xC7,0x04,0xC8,0x04,0xC9,0x05,0xC1,0x05,0xC2,0x05,0xC3,
};
static const DiskFileDesc g_file_front = { 2608, 6, g_front_chs };
#define CRC_FRONT 0xBD21

#define CRC_FSPLASH 0xDBC8

#define CRC_MUSBANK 0x95EA

#define CRC_FSELECT 0x9A85

#define CRC_FMAP 0xD62D

static const u8 g_jake_chs[12] = {
    0x0D,0xC6,0x0D,0xC7,0x0D,0xC8,0x0D,0xC9,0x0E,0xC1,0x0E,0xC2,
};
static const DiskFileDesc g_file_jake = { 3061, 6, g_jake_chs };
#define CRC_JAKE 0x945E

static const u8 g_elwood_chs[12] = {
    0x0E,0xC3,0x0E,0xC4,0x0E,0xC5,0x0E,0xC6,0x0E,0xC7,0x0E,0xC8,
};
static const DiskFileDesc g_file_elwood = { 2268, 6, g_elwood_chs };
#define CRC_ELWOOD 0xC741

#define CRC_L1WORLD 0xEE76

#define CRC_L1ENEMI 0x407C

#define CRC_L2WORLD 0xF7B4

#define CRC_L2ENEMI 0x7E01

#define CRC_L3WORLD 0x965B

#define CRC_L3ENEMI 0x6DA5

#define CRC_L3C1 0xBE12

#define CRC_L4WORLD 0x3942

#define CRC_L4ENEMI 0x8A0F

#define CRC_L5WORLD 0xAD6E

#define CRC_L5ENEMI 0xF196

#define CRC_L5C1 0xF847

#define CRC_L6WORLD 0x28FD

#define CRC_L6ENEMI 0x9411

#endif
