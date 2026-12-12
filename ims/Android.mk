# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026 ALBINsRAJ2025
# Stock MTK IMS service

LOCAL_PATH := $(call my-dir)

include $(CLEAR_VARS)
LOCAL_MODULE := MtkImsService
LOCAL_MODULE_OWNER := infinix
LOCAL_SRC_FILES := ImsService.apk
LOCAL_MODULE_CLASS := APPS
LOCAL_MODULE_SUFFIX := .apk
LOCAL_PRIVILEGED_MODULE := true
LOCAL_CERTIFICATE := platform
LOCAL_OPTIONAL_USES_LIBRARIES := \
    com.mediatek.op.ims.common \
    com.mediatek.ims.oemplugin \
    com.mediatek.ims.plugin \
    com.mediatek.ims.legacy \
    com.mediatek.wfo.legacy \
    mediatek-ims-wwop-common \
    mediatek-wfo-legacy
LOCAL_DEX_PREOPT := false
LOCAL_MULTILIB := 64
LOCAL_MODULE_TAGS := optional
include $(BUILD_PREBUILT)
