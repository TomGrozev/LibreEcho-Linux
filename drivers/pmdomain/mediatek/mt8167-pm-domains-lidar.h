/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef __SOC_MEDIATEK_MT8167_PM_DOMAINS_LIDAR_H
#define __SOC_MEDIATEK_MT8167_PM_DOMAINS_LIDAR_H

#include <linux/kconfig.h>

/*
 * On the LibreEcho Lidar board the GPU domains never raise PWR_ACK: 0x60c
 * reports them on while 0x610 stays clear, so powering them at probe times
 * out and aborts the whole scpsys controller.  mt8167.dtsi has no MFG
 * consumer, so keep the unused GPU off by default.
 *
 * Only the Lidar arm64 build enables this.  The radar_puffin and biscuit
 * arm32 zImage compiles this driver too and must keep the upstream caps.
 */
#if IS_ENABLED(CONFIG_MTK_SCPSYS_MT8167_LIDAR)
#define MT8167_MFG_DOMAIN_CAPS	, .caps = MTK_SCPD_KEEP_DEFAULT_OFF
#else
#define MT8167_MFG_DOMAIN_CAPS
#endif

#endif /* __SOC_MEDIATEK_MT8167_PM_DOMAINS_LIDAR_H */
