# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026 ALBINsRAJ2025

LOCAL_PATH := $(call my-dir)

GAPPS_DIR := ../../../../vendor/gapps/mtg-12.1

define gapps-prebuilt
include $(CLEAR_VARS)
LOCAL_MODULE := $(1)
LOCAL_SRC_FILES := $(GAPPS_DIR)/$(2)
LOCAL_MODULE_CLASS := APPS
LOCAL_MODULE_SUFFIX := .apk
LOCAL_CERTIFICATE := PRESIGNED
LOCAL_MODULE_TAGS := optional
LOCAL_DEX_PREOPT := false
LOCAL_MODULE_PATH := $(3)
$(if $(4),LOCAL_PRIVILEGED_MODULE := true)
$(if $(5),LOCAL_OPTIONAL_USES_LIBRARIES := $(5))
include $(BUILD_PREBUILT)
endef

$(eval $(call gapps-prebuilt,GoogleCalendarSyncAdapter,system/product/app/GoogleCalendarSyncAdapter/GoogleCalendarSyncAdapter.apk,$(TARGET_OUT_PRODUCT)/app/GoogleCalendarSyncAdapter,))
$(eval $(call gapps-prebuilt,GoogleContactsSyncAdapter,system/product/app/GoogleContactsSyncAdapter/GoogleContactsSyncAdapter.apk,$(TARGET_OUT_PRODUCT)/app/GoogleContactsSyncAdapter,,org.apache.http.legacy))
$(eval $(call gapps-prebuilt,MarkupGoogle,system/product/app/MarkupGoogle/MarkupGoogle.apk,$(TARGET_OUT_PRODUCT)/app/MarkupGoogle,))
$(eval $(call gapps-prebuilt,PrebuiltExchange3Google,system/product/app/PrebuiltExchange3Google/PrebuiltExchange3Google.apk,$(TARGET_OUT_PRODUCT)/app/PrebuiltExchange3Google,))
$(eval $(call gapps-prebuilt,SpeechServicesByGoogle,system/product/app/SpeechServicesByGoogle/SpeechServicesByGoogle.apk,$(TARGET_OUT_PRODUCT)/app/SpeechServicesByGoogle,))
$(eval $(call gapps-prebuilt,talkback,system/product/app/talkback/talkback.apk,$(TARGET_OUT_PRODUCT)/app/talkback,))

$(eval $(call gapps-prebuilt,AndroidAutoStub,system/product/priv-app/AndroidAutoStub/AndroidAutoStub.apk,$(TARGET_OUT_PRODUCT)/priv-app/AndroidAutoStub,true))
$(eval $(call gapps-prebuilt,GmsCore,system/product/priv-app/GmsCore/GmsCore.apk,$(TARGET_OUT_PRODUCT)/priv-app/GmsCore,true,org.apache.http.legacy com.android.media.remotedisplay com.android.location.provider org.carconnectivity.android.digitalkey.secureelement org.carconnectivity.android.digitalkey.timesync com.google.android.ble samsung.uwb androidx.window.extensions androidx.window.sidecar com.google.android.wearable))
$(eval $(call gapps-prebuilt,GooglePartnerSetup,system/product/priv-app/GooglePartnerSetup/GooglePartnerSetup.apk,$(TARGET_OUT_PRODUCT)/priv-app/GooglePartnerSetup,true,org.apache.http.legacy))
$(eval $(call gapps-prebuilt,GoogleRestore,system/product/priv-app/GoogleRestore/GoogleRestore.apk,$(TARGET_OUT_PRODUCT)/priv-app/GoogleRestore,true))
$(eval $(call gapps-prebuilt,Phonesky,system/product/priv-app/Phonesky/Phonesky.apk,$(TARGET_OUT_PRODUCT)/priv-app/Phonesky,true,org.apache.http.legacy androidx.window.extensions androidx.window.sidecar))
$(eval $(call gapps-prebuilt,Velvet,system/product/priv-app/Velvet/Velvet.apk,$(TARGET_OUT_PRODUCT)/priv-app/Velvet,true,org.apache.http.legacy androidx.window.extensions androidx.window.sidecar))

$(eval $(call gapps-prebuilt,GmsOverlay,system/product/overlay/GmsOverlay.apk,$(TARGET_OUT_PRODUCT)/overlay,))
$(eval $(call gapps-prebuilt,GmsSettingsProviderOverlay,system/product/overlay/GmsSettingsProviderOverlay.apk,$(TARGET_OUT_PRODUCT)/overlay,))

$(eval $(call gapps-prebuilt,GoogleFeedback,system/system_ext/priv-app/GoogleFeedback/GoogleFeedback.apk,$(TARGET_OUT_SYSTEM_EXT)/priv-app/GoogleFeedback,true,org.apache.http.legacy))
$(eval $(call gapps-prebuilt,GoogleServicesFramework,system/system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk,$(TARGET_OUT_SYSTEM_EXT)/priv-app/GoogleServicesFramework,true,org.apache.http.legacy))
$(eval $(call gapps-prebuilt,SetupWizard,system/system_ext/priv-app/SetupWizard/SetupWizard.apk,$(TARGET_OUT_SYSTEM_EXT)/priv-app/SetupWizard,true,org.apache.http.legacy))
