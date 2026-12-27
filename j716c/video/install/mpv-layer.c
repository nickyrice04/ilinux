/* A thin layer between mpv and the video decoder's VA driver. It loads that driver unchanged from the folder it is in itself
 * and passes every call on. Only two things differ:
 *  1. The decoder does not add AV1 film grain, and grain added afterwards by mpv lacks its colour part. So the settings of a
 *     picture from a stream with grain are refused, on the first frame already. mpv then plays that video in software from
 *     its beginning. (Needs vd-lavc-film-grain=cpu in mpv, or the settings do not say that there is grain.)
 *  2. A picture that failed to decode is reported only when mpv wants to show it. With AV1 mpv then goes on for ever without
 *     a picture. So after one failed picture nothing more is decoded, and mpv changes to software after three refusals. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <va/va.h>
#include <va/va_backend.h>

_Static_assert(sizeof(VADecPictureParameterBufferAV1) != sizeof(VAPictureParameterBufferH264) &&
	       sizeof(VADecPictureParameterBufferAV1) != sizeof(VAPictureParameterBufferHEVC) &&
	       sizeof(VADecPictureParameterBufferAV1) != sizeof(VADecPictureParameterBufferVP9), "told apart by size");
static struct VADriverVTable real;
static atomic_int failed;

static VAStatus seen(VAStatus s) { if (s == VA_STATUS_ERROR_DECODING_ERROR) atomic_store(&failed, 1); return s; }
static VAStatus create_context(VADriverContextP c, VAConfigID cfg, int w, int h, int flag, VASurfaceID *t, int n, VAContextID *out)
{
	atomic_store(&failed, 0);   /* the next video gets a fresh start */
	return real.vaCreateContext(c, cfg, w, h, flag, t, n, out);
}
static VAStatus create_buffer(VADriverContextP c, VAContextID context, VABufferType type, unsigned int size, unsigned int n, void *data, VABufferID *id)
{
	if (type == VAPictureParameterBufferType && size == sizeof(VADecPictureParameterBufferAV1) && data &&
	    ((const VADecPictureParameterBufferAV1 *)data)->seq_info_fields.fields.film_grain_params_present)
		return VA_STATUS_ERROR_UNSUPPORTED_PROFILE;
	return real.vaCreateBuffer(c, context, type, size, n, data, id);
}
static VAStatus begin(VADriverContextP c, VAContextID context, VASurfaceID s) { return atomic_load(&failed) ? VA_STATUS_ERROR_DECODING_ERROR : real.vaBeginPicture(c, context, s); }
static VAStatus sync(VADriverContextP c, VASurfaceID s) { return seen(real.vaSyncSurface(c, s)); }
static VAStatus sync2(VADriverContextP c, VASurfaceID s, uint64_t ns) { return seen(real.vaSyncSurface2(c, s, ns)); }
static VAStatus export(VADriverContextP c, VASurfaceID s, uint32_t type, uint32_t flags, void *d) { return seen(real.vaExportSurfaceHandle(c, s, type, flags, d)); }

#define JOIN(a, b) __vaDriverInit_##a##_##b
#define INIT(a, b) JOIN(a, b)
VAStatus INIT(VA_MAJOR_VERSION, VA_MINOR_VERSION)(VADriverContextP c);
__attribute__((visibility("default"))) VAStatus INIT(VA_MAJOR_VERSION, VA_MINOR_VERSION)(VADriverContextP c)
{
	Dl_info me; char path[512], name[40]; const char *end; void *lib; VAStatus (*init)(VADriverContextP) = NULL;
	if (!dladdr((void *)seen, &me) || !me.dli_fname || !(end = strrchr(me.dli_fname, '/'))) return VA_STATUS_ERROR_UNKNOWN;
	if (snprintf(path, sizeof path, "%.*s/v4l2_request_drv_video.so", (int)(end - me.dli_fname), me.dli_fname) >= (int)sizeof path) return VA_STATUS_ERROR_UNKNOWN;
	if (!(lib = dlopen(path, RTLD_NOW | RTLD_LOCAL))) return VA_STATUS_ERROR_UNKNOWN;
	for (int minor = VA_MINOR_VERSION; minor >= 0 && !init; minor--) {
		snprintf(name, sizeof name, "__vaDriverInit_%d_%d", VA_MAJOR_VERSION, minor);
		init = (VAStatus (*)(VADriverContextP))dlsym(lib, name);
	}
	VAStatus s = init ? init(c) : (VAStatus)VA_STATUS_ERROR_UNKNOWN;
	if (s != VA_STATUS_SUCCESS) { dlclose(lib); return s; }
	struct VADriverVTable *t = c->vtable;
	if (t->vaBeginPicture == begin) return s;
	real = *t; t->vaCreateContext = create_context; t->vaCreateBuffer = create_buffer; t->vaBeginPicture = begin;
	if (t->vaSyncSurface) t->vaSyncSurface = sync;
	if (t->vaSyncSurface2) t->vaSyncSurface2 = sync2;
	if (t->vaExportSurfaceHandle) t->vaExportSurfaceHandle = export;
	return s;
}
