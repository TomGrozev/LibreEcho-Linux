/* SPDX-License-Identifier: GPL-2.0 */
#ifndef __MUSB_MEDIATEK_LIDAR_H
#define __MUSB_MEDIATEK_LIDAR_H

#include <linux/kconfig.h>

struct device_node;
struct musb_platform_ops;

#if IS_ENABLED(CONFIG_USB_MUSB_MEDIATEK_LIDAR)
#define MUSB_MEDIATEK_LIDAR_OPS_FIELD \
	struct musb_platform_ops ops;

const struct musb_platform_ops *
mtk_musb_lidar_platform_ops(struct device_node *np,
			    struct musb_platform_ops *ops);

#define MUSB_MEDIATEK_PLATFORM_OPS(np, glue, fallback) \
	mtk_musb_lidar_platform_ops((np), &(glue)->ops)
#else
#define MUSB_MEDIATEK_LIDAR_OPS_FIELD
#define MUSB_MEDIATEK_PLATFORM_OPS(np, glue, fallback) (fallback)
#endif

#endif /* __MUSB_MEDIATEK_LIDAR_H */
