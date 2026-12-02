# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026 ALBINsRAJ2025

X663_GAPPS ?= true

ifeq ($(X663_GAPPS),true)
GAPPS_DIR ?= vendor/gapps/mtg-12.1

ifeq ($(wildcard $(GAPPS_DIR)/system/product/priv-app/GmsCore/GmsCore.apk),)
$(error MindTheGapps payload missing at $(GAPPS_DIR); run device/infinix/X663/gapps/fetch-gapps.sh or set X663_GAPPS=false)
endif

GAPPS_PRODUCT_FILES := $(shell cd $(GAPPS_DIR)/system/product && find . -type f ! -name '*.apk' | sed 's|^\./||' | sort)
GAPPS_SYSTEM_EXT_FILES := $(shell cd $(GAPPS_DIR)/system/system_ext && find . -type f ! -name '*.apk' | sed 's|^\./||' | sort)

PRODUCT_COPY_FILES += $(foreach f,$(GAPPS_PRODUCT_FILES),$(GAPPS_DIR)/system/product/$(f):$(TARGET_COPY_OUT_PRODUCT)/$(f))
PRODUCT_COPY_FILES += $(foreach f,$(GAPPS_SYSTEM_EXT_FILES),$(GAPPS_DIR)/system/system_ext/$(f):$(TARGET_COPY_OUT_SYSTEM_EXT)/$(f))

PRODUCT_PACKAGES += \
    AndroidAutoStub \
    GmsCore \
    GmsOverlay \
    GmsSettingsProviderOverlay \
    GoogleCalendarSyncAdapter \
    GoogleContactsSyncAdapter \
    GoogleFeedback \
    GooglePartnerSetup \
    GoogleRestore \
    GoogleServicesFramework \
    MarkupGoogle \
    Phonesky \
    PrebuiltExchange3Google \
    SetupWizard \
    SpeechServicesByGoogle \
    Velvet \
    talkback
else
$(warning X663_GAPPS=false: MindTheGapps excluded from this product)
endif
