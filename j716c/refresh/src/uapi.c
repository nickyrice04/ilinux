#include <stdio.h>
#include <stddef.h>
#include HDR
#define S(t) printf("size " #t " %zu\n", sizeof(struct t))
#define O(t,f) printf("off " #t "." #f " %zu\n", offsetof(struct t,f))
#define F(x) printf("bit " #x " %#llx\n", (unsigned long long)(x))
int main(void){
 S(drm_asahi_params_global);O(drm_asahi_params_global,features);O(drm_asahi_params_global,gpu_generation);O(drm_asahi_params_global,chip_id);O(drm_asahi_params_global,usc_generation);O(drm_asahi_params_global,gpu_hal_generation);O(drm_asahi_params_global,memory_limit);O(drm_asahi_params_global,client_memory_limit);
 S(drm_asahi_vm_create);S(drm_asahi_vm_bind);S(drm_asahi_gem_bind_op);S(drm_asahi_gem_create);S(drm_asahi_gem_mmap_offset);S(drm_asahi_gem_bind_object);S(drm_asahi_queue_create);S(drm_asahi_submit);S(drm_asahi_cmd_header);S(drm_asahi_attachment);S(drm_asahi_get_time);S(drm_asahi_get_params);S(drm_asahi_sync);
 F(DRM_IOCTL_ASAHI_SUBMIT);F(DRM_IOCTL_ASAHI_VM_BIND);F(DRM_IOCTL_ASAHI_VM_CREATE);F(DRM_IOCTL_ASAHI_QUEUE_CREATE);F(DRM_IOCTL_ASAHI_GEM_CREATE);F(DRM_IOCTL_ASAHI_GET_PARAMS);F(DRM_IOCTL_ASAHI_GEM_BIND_OBJECT);F(DRM_IOCTL_ASAHI_GET_TIME);
#ifdef K
 S(drm_asahi_cmd_render); S(drm_asahi_cmd_compute); S(drm_asahi_cmd_render_m5);
#else
 S(drm_asahi_cmd_render); S(drm_asahi_cmd_render_with_prior); S(drm_asahi_cmd_render_with_stage_prefixes); S(drm_asahi_cmd_render_with_ray_query); S(drm_asahi_cmd_render_staged); S(drm_asahi_cmd_compute); S(drm_asahi_cmd_compute_with_prior);
#endif
 return 0;}
