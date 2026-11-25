/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _LEDS_IS31FL32XX_LIDAR_H
#define _LEDS_IS31FL32XX_LIDAR_H

#include <linux/kconfig.h>

/*
 * The IS31FL3236A shares the IS31FL3236 register map and frame attributes,
 * which the LibreEcho Lidar light ring uses.  Radar Puffin and Biscuit run
 * the stock per-LED behaviour and must not treat the 3236A as a 3236.
 */
#if IS_ENABLED(CONFIG_LEDS_IS31FL32XX_LIDAR)
#define IS31FL3236_FAMILY(cdef) \
	((cdef) == &is31fl3236_cdef || (cdef) == &is31fl3236a_cdef)
#else
#define IS31FL3236_FAMILY(cdef) ((cdef) == &is31fl3236_cdef)
#endif

#endif /* _LEDS_IS31FL32XX_LIDAR_H */
