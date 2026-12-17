#ifndef FRONT_H
#define FRONT_H

#include "fdc.h"

#ifdef PLUS_BUILD
#define FRONT_BASE 0xC000
#define FRONT_RUN  0xC000
#define FRONT_MAP  0xC003
#else
#define FRONT_BASE 0x4000
#define FRONT_RUN  0x4000
#define FRONT_MAP  0x4003
#endif

#endif // FRONT_H
