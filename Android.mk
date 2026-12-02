# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026 ALBINsRAJ2025
# Filtered stock init scripts

LOCAL_PATH := $(call my-dir)

X663_INIT_SRC := $(TOPDIR)vendor/infinix/X663/proprietary/etc/init/hw
X663_INIT_OUT ?= $(if $(OUT_DIR),$(OUT_DIR),out)/target/product/$(if $(TARGET_DEVICE),$(TARGET_DEVICE),X663)/obj/X663-INIT
X663_INIT_TOOL := $(LOCAL_PATH)/init-rc-filter.sh
X663_INIT_RC := init.mt6768.rc factory_init.rc meta_init.rc

define x663-filter-init-rc
$(X663_INIT_OUT)/$(1): $(X663_INIT_SRC)/$(1) $(X663_INIT_TOOL)
	@sh $(X663_INIT_TOOL) $$< $$@
endef

$(foreach rc,$(X663_INIT_RC),$(eval $(call x663-filter-init-rc,$(rc))))

include $(call all-subdir-makefiles)
