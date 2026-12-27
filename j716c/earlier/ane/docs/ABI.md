# accel/ane uapi: build 58 vs upstream main

- build 58 header sha256 `7baf02e114e57ea263c5f2c6e2898cd9c62fac3ca185b04ecc4f12a89d4b69f0`
- main header sha256 `3e312b9a7c7f0a9a72674332f6a677a0a5973b18ee07c50024f173079c9384e6`
- Layouts and numbers come from gcc compiling each real header on aarch64.

## Ioctls

| ioctl | build 58 | main | status |
|---|---|---|---|
| BO_FREE | `0xc0086442` | `0xc0086442` | same |
| BO_INIT | `0xc0186441` | `0xc0186441` | same |
| EXEC | `0xc0206446` | `0xc0206446` | same |
| GET_CAPS | `0xc0206440` | `0xc0306440` | **size changed** |
| H16_EXEC | `0x40106448` | `0x40106448` | same |
| H16_EXEC_SYNC | `0xc018644a` | `0xc020644a` | **size changed** |
| H16_EXEC_TIMELINE | - | `0x4028644b` | main only |
| H16_EXPORT_DMABUF | `0xc0106449` | `0xc0106449` | same |
| H16_LOAD | `0xc0586447` | `0xc0f86447` | **size changed** |
| H16_SURFACE_CREATE | - | `0xc010644c` | main only |
| PROC_CREATE | `0xc0086445` | `0xc0086445` | same |
| PROG_LOAD | `0xc0206444` | `0xc0206444` | same |
| SUBMIT | `0xc0986443` | `0xc0986443` | same |

## Structs

| struct | 58 size | main size | change |
|---|---|---|---|
| drm_ane_bo_free | 8 | 8 | same |
| drm_ane_bo_init | 24 | 24 | same |
| drm_ane_exec | 32 | 32 | same |
| drm_ane_exec_io | 32 | 32 | same |
| drm_ane_generic_bind | 24 | 24 | same |
| drm_ane_get_caps | 32 | 48 | adds h16_max_surfaces@32, h16_max_outputs@36, cap_flags@40 |
| drm_ane_h16_buffer | 16 | 16 | same |
| drm_ane_h16_exec | 16 | 16 | same |
| drm_ane_h16_exec_sync | 24 | 32 | adds bank_idx@24, reserved[7]@25 |
| drm_ane_h16_exec_timeline | - | 40 | main only |
| drm_ane_h16_export_dmabuf | 16 | 16 | adds bank_idx@12, reserved[3]@13; drops pad@12 |
| drm_ane_h16_load | 88 | 248 | adds bank_count@36, reserved[3]@37, ext_surface_size[DRM_ANE_H16_SURFACES_EXT]@88, ext_surface_direction[DRM_ANE_H16_SURFACES_EXT]@184, external_surfaces_ptr@232, external_surface_count@240, external_pad@244; drops pad@36 |
| drm_ane_h16_section | 16 | 16 | same |
| drm_ane_h16_surface_create | - | 16 | main only |
| drm_ane_proc_create | 8 | 8 | same |
| drm_ane_prog_load | 32 | 32 | same |
| drm_ane_section | 24 | 24 | same |
| drm_ane_submit | 152 | 152 | same |

## Macros that differ

| macro | build 58 | main |
|---|---|---|
| DRM_ANE_CAP_H16_EXTERNAL_SURFACES | - | 2 |
| DRM_ANE_CAP_H16_NO_REPLAY_SNAPSHOT | - | 1 |
| DRM_ANE_CHIP_H18 | - | 18 |
| DRM_ANE_H16_EXEC_TIMELINE | - | 11 |
| DRM_ANE_H16_LOAD_EXTERNAL_SURFACES | - | 2 |
| DRM_ANE_H16_LOAD_SURFACES | - | 1 |
| DRM_ANE_H16_MAX_BANKS | - | 8 |
| DRM_ANE_H16_SURFACES_EXT | - | 12 |
| DRM_ANE_H16_SURFACES_MAX | - | 16 |
| DRM_ANE_H16_SURFACE_CREATE | - | 12 |

## Build 58 field offsets

| struct | size | fields (name@offset) |
|---|---|---|
| drm_ane_bo_free | 8 | handle@0, pad@4 |
| drm_ane_bo_init | 24 | handle@0, pad@4, size@8, offset@16 |
| drm_ane_exec | 32 | prog_id@0, proc_id@4, priority@8, timeout_ms@12, count@16, pad@20, io_ptr@24 |
| drm_ane_exec_io | 32 | buffer_id@0, bo_handle@4, type@8, flags@12, reserved@16, size@24 |
| drm_ane_generic_bind | 24 | buffer_id@0, bo_handle@4, type@8, pad@12, size@16 |
| drm_ane_get_caps | 32 | flags@0, size@4, abi_version@8, chip_family@12, section_size@16, bind_size@20, exec_io_size@24, pad@28 |
| drm_ane_h16_buffer | 16 | ptr@0, size@8 |
| drm_ane_h16_exec | 16 | buffers_ptr@0, count@8, flags@12 |
| drm_ane_h16_exec_sync | 24 | buffers_ptr@0, count@8, flags@12, in_fence_fd@16, out_fence_fd@20 |
| drm_ane_h16_export_dmabuf | 16 | index@0, flags@4, fd@8, pad@12 |
| drm_ane_h16_load | 88 | hwx_ptr@0, hwx_size@8, sections_ptr@16, section_count@24, flags@28, surface_count@32, pad@36, surface_size[DRM_ANE_H16_SURFACES]@40, surface_direction[DRM_ANE_H16_SURFACES]@72 |
| drm_ane_h16_section | 16 | kind@0, size@4, data_ptr@8 |
| drm_ane_proc_create | 8 | prog_id@0, proc_id_out@4 |
| drm_ane_prog_load | 32 | sections_ptr@0, generic_ptr@8, section_count@16, generic_count@20, prog_id_out@24, pad@28 |
| drm_ane_section | 24 | id@0, bo_handle@4, size@8, offset@16 |
| drm_ane_submit | 152 | tsk_size@0, td_count@8, td_size@12, handles[DRM_ANE_TILE_COUNT]@16, btsp_handle@144, pad@148 |
