/* drmparams: read-only DRM_IOCTL_VERSION and DRM_IOCTL_ASAHI_GET_PARAMS (group 0) on the render node.
 *
 * Built against the build 79 kernel uAPI (vk/uapi/asahi_drm.h = asahi_drm.h@79-eaa4888e, whose
 * struct drm_asahi_params_global has the same layout as at 58-84734bd0; tools/uapi_abi.py). It creates no VM,
 * queue or buffer and submits nothing. The reply buffer is zero-filled first (the header asks for it), the
 * kernel is told the full size, and the output is one JSON line. Core masks are reduced to counts. Chip and
 * GPU identifiers are model numbers, not serials.
 *
 *   drmparams [--device PATH]      default /dev/dri/renderD128; exit 0 ok, 2 unavailable
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include "drm.h"
#include "asahi_drm.h"

_Static_assert(sizeof(struct drm_asahi_params_global) == 624, "params_global layout differs from 58/79 (624 bytes)");

static int fail(const char *what, int err)
{
	printf("{\"tool\":\"drmparams\",\"error\":\"%s\",\"errno\":%d,\"strerror\":\"%s\"}\n", what, err, strerror(err));
	return 2;
}

int main(int argc, char **argv)
{
	const char *dev = "/dev/dri/renderD128";
	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--device") && i + 1 < argc)
			dev = argv[++i];
		else {
			fprintf(stderr, "usage: drmparams [--device PATH]\n");
			return 2;
		}
	}
	alarm(5);
	int fd = open(dev, O_RDWR | O_CLOEXEC | O_NOCTTY);
	if (fd < 0)
		return fail("open", errno);

	char name[64] = {0}, date[64] = {0}, desc[128] = {0};
	struct drm_version v = {0};
	v.name = name; v.name_len = sizeof(name) - 1;
	v.date = date; v.date_len = sizeof(date) - 1;
	v.desc = desc; v.desc_len = sizeof(desc) - 1;
	if (ioctl(fd, DRM_IOCTL_VERSION, &v))
		return fail("DRM_IOCTL_VERSION", errno);
	if (strcmp(name, "aurora") && strcmp(name, "asahi")) {
		printf("{\"tool\":\"drmparams\",\"error\":\"not an Apple AGX driver\",\"driver\":\"%.32s\"}\n", name);
		return 2;
	}

	struct drm_asahi_params_global p;
	memset(&p, 0, sizeof(p));
	struct drm_asahi_get_params gp = {0};
	gp.param_group = 0;
	gp.pointer = (uint64_t)(uintptr_t)&p;
	gp.size = sizeof(p);
	if (ioctl(fd, DRM_IOCTL_ASAHI_GET_PARAMS, &gp))
		return fail("DRM_IOCTL_ASAHI_GET_PARAMS", errno);
	close(fd);

	int masks = 0, cores = 0;
	for (int i = 0; i < DRM_ASAHI_MAX_CLUSTERS; i++)
		if (p.core_masks[i]) {
			masks++;
			cores += __builtin_popcountll(p.core_masks[i]);
		}
	printf("{\"tool\":\"drmparams\",\"driver\":\"%s\",\"version\":[%d,%d,%d],\"date\":\"%s\","
	       "\"features\":\"0x%016" PRIx64 "\",\"feature_bits\":[",
	       name, v.version_major, v.version_minor, v.version_patchlevel, date, (uint64_t)p.features);
	for (int b = 0, first = 1; b < 64; b++)
		if (p.features >> b & 1) {
			printf("%s%d", first ? "" : ",", b);
			first = 0;
		}
	printf("],\"gpu_generation\":%u,\"gpu_variant\":\"%c\",\"gpu_revision\":\"0x%02x\",\"chip_id\":\"0x%04x\","
	       "\"num_dies\":%u,\"num_clusters_total\":%u,\"num_cores_per_cluster\":%u,\"clusters_with_cores\":%d,"
	       "\"cores_enabled\":%d,\"max_frequency_khz\":%u,\"vm_start\":\"0x%" PRIx64 "\",\"vm_end\":\"0x%" PRIx64 "\","
	       "\"vm_kernel_min_size\":%" PRIu64 ",\"max_commands_per_submission\":%u,\"max_attachments\":%u,"
	       "\"command_timestamp_frequency_hz\":%" PRIu64 ",\"usc_generation\":%u,\"gpu_hal_generation\":%u,"
	       "\"memory_limit\":%" PRIu64 ",\"client_memory_limit\":%" PRIu64 ",\"max_mesh_workgroups\":%u}\n",
	       p.gpu_generation, (p.gpu_variant >= 32 && p.gpu_variant < 127) ? (char)p.gpu_variant : '?',
	       p.gpu_revision, p.chip_id, p.num_dies, p.num_clusters_total, p.num_cores_per_cluster, masks, cores,
	       p.max_frequency_khz, (uint64_t)p.vm_start, (uint64_t)p.vm_end, (uint64_t)p.vm_kernel_min_size,
	       p.max_commands_per_submission, p.max_attachments, (uint64_t)p.command_timestamp_frequency_hz,
	       p.usc_generation, p.gpu_hal_generation, (uint64_t)p.memory_limit, (uint64_t)p.client_memory_limit,
	       p.max_mesh_workgroups);
	return 0;
}
