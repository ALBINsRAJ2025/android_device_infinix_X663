# Vendor SELinux policy (port)

The stock vendor policy is MediaTek's Android 12 policy (version 31) plus the
vendor rules. Only the vendor rules are in the device's vendor tree. AOSP 12
compiles the vendor policy from `.te` sources in
`BOARD_VENDOR_SEPOLICY_DIRS`; a prebuilt `vendor_sepolicy.cil` cannot be fed
into the policy build.

## Contents

```
sepolicy/
├── README.md              this file
├── convert_cil_to_te.py   converts the stock vendor_sepolicy.cil to .te
├── tests/                 converter regression tests
├── aosp_provided_types.txt  AOSP 12.1 types (declarations to skip)
├── aosp_provided_attrs.txt  AOSP 12.1 names (types and attributes)
├── vendor.te              the converted vendor policy
├── file_contexts          stock vendor file labels
├── property_contexts      stock vendor property labels
├── service_contexts       stock vendor service labels
├── hwservice_contexts     stock vendor hwservice labels
├── seapp_contexts         stock vendor seapp labels
├── vndservice_contexts    stock vnd service labels
└── mtk_platform.te        MTK platform symbols to add
```

The context files must keep these names: the build reads `file_contexts`,
`property_contexts`, `service_contexts`, `hwservice_contexts`, `seapp_contexts`
and `vndservice_contexts` by name from every policy directory. A file called
`vendor_file_contexts` is never read.

## Conversion

```bash
python3 sepolicy/convert_cil_to_te.py \
    /sdcard/x663project/stock_firmware/unpacked/sepolicy/vendor_sepolicy.cil \
    sepolicy/vendor.te \
    --types sepolicy/aosp_provided_types.txt \
    --attrs sepolicy/aosp_provided_attrs.txt \
    --strip-version-suffix _31_0 \
    --platform-cil /tmp/stock_v/etc/selinux/plat_pub_versioned.cil \
    --genfs-contexts sepolicy/vendor/genfs_contexts
```

Keeps every `allow`/`dontaudit`/`allowxperm`/`type_transition`/`genfscon`
rule; skips AOSP 12.1-declared types (124) and attributes; drops
`neverallow` (AOSP runs that check), `roletype` (single role `r`) and
`typealias` (expanded). The stock `genfscon` labels are written to a
`genfs_contexts` file, because `genfscon` is not a `.te` rule.

A `typeattributeset` in the stock CIL states the whole membership of an
attribute, so it repeats the platform memberships. The converter keeps a
membership only when the platform does not already hold it: the member must
not be a platform type, or the attribute must not be a platform name. The
platform names come from `aosp_provided_types.txt` and
`aosp_provided_attrs.txt`; the stock `plat_pub_versioned.cil` is not used for
this decision because it describes the stock platform, not the Lineage 19.1
platform this tree builds against.

The converter fails on a construct it cannot render instead of dropping it.
`base_typeattr_N` masks are build artefacts of `checkpolicy`; the rules that
use them are rendered with the `.te` set syntax (`{ domain -isolated_app }`),
using the mask definition from the platform policy passed in
`--platform-cil`.

The output is deterministic and reproduces `vendor.te` statement for
statement. The only differences are the two rules that the tree drops on
purpose: the wifi supplicant `wpa_socket` file transition, which Lineage's
`system/sepolicy/vendor` already declares, and the `timed_output` vibrator
genfs label, which Lineage's common policy already declares.

## Tests

```bash
cd sepolicy/tests
X663_STOCK_CIL=<stock vendor_sepolicy.cil> \
X663_PLATFORM_CIL=<stock plat_pub_versioned.cil> \
python3 -m unittest test_convert_cil_to_te
```

The suite covers the parser (nested expressions, quoted strings, comments,
unbalanced input), the renderer (allow, extended permissions, ioctl lists and
ranges, genfs labels, MLS ranges, named type transitions, set expressions),
the unsupported-syntax errors, the platform membership rule and the semantic
comparison of the generated `.te` against the stock CIL. It also checks that
the converter reproduces the committed `vendor.te` and `vendor/genfs_contexts`
statement for statement. Without the two environment variables the
stock-wide tests are skipped and the unit tests still run.

## Enabling

The source policy port is enabled by default in `BoardConfig.mk`:

```make
X663_SEPOLICY_PORT ?= true

X663_SEPOLICY_DIRS :=
ifeq ($(X663_SEPOLICY_PORT),true)
X663_SEPOLICY_DIRS += $(DEVICE_PATH)/sepolicy
X663_SEPOLICY_DIRS += $(DEVICE_PATH)/sepolicy/vendor
endif
BOARD_VENDOR_SEPOLICY_DIRS := $(X663_SEPOLICY_DIRS)
```

`BOARD_SEPOLICY_VERS := 31.0` is set unconditionally in `BoardConfig.mk`: the
stock vendor policy and the stock vendor manifest are both version 31.0, and
the mixed build (platform 32.0, vendor 31.0) compiles the ported policy against
`prebuilts/api/31.0`.

`device.mk` sets `PRODUCT_PRECOMPILED_SEPOLICY := false`. The vendor makefile
filters the stock `proprietary/etc/selinux` payload out of `PRODUCT_COPY_FILES`;
the stock CIL is retained in the vendor checkout only as the conversion and
comparison input. Thus the intended `/vendor/etc/selinux/vendor_sepolicy.cil`
comes from the source policy directories, not the extracted stock CIL. The
stock ODM policy remains a separate input at `/vendor/odm/etc/selinux/`.

## Mixed-build compat

The mixed build also compiles Lineage's current `system_ext` policy (32.0)
against the 31.0 platform prebuilts. Two attributes from
`system/sepolicy/public/attributes` are new in 32.0 and missing from the 31.0
prebuilts:

| Attribute | Used by |
| --- | --- |
| `sdcard_posix_contextmount_type` | `device/lineage/sepolicy/common/private/file.te` |
| `hal_service_type` | `device/lineage/sepolicy/common/dynamic/service.te` |

`sepolicy_compat/public/attributes` declares both and `BoardConfig.mk`
prepends that directory:

```make
BOARD_SYSTEM_EXT_PUBLIC_PREBUILT_DIRS = $(DEVICE_PATH)/sepolicy_compat/public $(SYSTEM_EXT_PUBLIC_POLICY)
```

The variable is recursive on purpose: it is read after
`SYSTEM_EXT_PUBLIC_POLICY` is filled in, so the Lineage `system_ext` public
policy stays in the list. Only mixed builds read it; normal builds never see
the directory. The pair above is the complete set: every identifier used by
`device/lineage/sepolicy/common` and by the 32.0 `system/sepolicy/vendor`
sources resolves against the 31.0 prebuilts once both are declared.

## Build-time neverallow assertions

The 31.0 prebuilts still carry the Android 12.0 neverallows, while the
`system_ext` policy compiled in this mixed build is Lineage's 12L policy.
Android 12L's current `public/domain.te` exempts the `recovery` and
`sdcard_posix_contextmount_type` rules below; the 31.0 prebuilts do not, and
reject them:

| Rejected rule | Rejecting prebuilt |
| --- | --- |
| `allow vold sdcard_posix:filesystem relabelto` | `prebuilts/api/31.0/public/domain.te:512` |
| `allow recovery rootfs:file { create_file_perms link }` | `prebuilts/api/31.0/public/domain.te:508` |
| `allow recovery self:capability mknod` | `prebuilts/api/31.0/public/domain.te:383` |

`BoardConfig.mk` turns the build-time assertions off for every variant except
`user`:

```make
ifneq ($(TARGET_BUILD_VARIANT),user)
SELINUX_IGNORE_NEVERALLOWS := true
endif
```

The switch affects the compile-time check only. No domain becomes permissive,
every `allow` rule is kept, and the policy installed on the device is still
enforcing. `user` builds keep the assertions and still stop at the same three
rules until the vendor policy port replaces the mixed `system_ext` input.

If explicitly disabled with `X663_SEPOLICY_PORT := false`, the build falls
back to the platform policy plus AOSP generic vendor policy and device-specific
vendor rules are missing. With the default enabled, `vendor.te` and the
associated context files are compiled and installed. A full Android build is
still required to verify the generated image contents.
