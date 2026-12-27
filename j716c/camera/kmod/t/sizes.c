#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
typedef uint32_t u32; typedef uint64_t u64;
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define min(a,b) ((a)<(b)?(a):(b))
#define max(a,b) ((a)>(b)?(a):(b))
#define round_down(x,y) ((x)/(y)*(y))
#define GFP_KERNEL 0
#define ENOMEM 12
static u32 gcd(u32 a,u32 b){while(b){u32 t=a%b;a=b;b=t;}return a;}
static void *devm_kcalloc(void *d,size_t n,size_t s,int f){return calloc(n,s);}
struct coord {
	u32 x;
	u32 y;
};
struct isp_preset {
	u32 index;
	struct coord input_dim;
	struct coord output_dim;
	struct coord crop_offset;
	struct coord crop_size;
	/* Processed P010 geometry established by preview or a config reply. */
	bool p010;
};
struct apple_isp { void *dev; struct isp_preset *presets; unsigned num_presets; };
static const struct coord isp_call_sizes[] = {
	{ 640, 480 }, { 1280, 720 }, { 1920, 1080 }, { 1080, 1920 },
	{ 1760, 1328 }, { 1328, 1760 }, { 1552, 1552 },
	{ 1280, 960 }, { 960, 1280 },
};

/*
 * CH_CROP[_SCL1]_SET takes x/y/width/height independently of the output
 * dimensions in CH_OUTPUT_CONFIG[_SCL1]_SET. Stay within an established
 * processed crop, rather than the sensor input (which may contain stacked
 * rows). Use the largest exact-aspect crop, centred on the chroma grid,
 * with no upscaling. Neither command reports a scaler limit or rotation.
 */
static bool isp_size_from_crop(const struct isp_preset *source,
			       struct coord size, struct isp_preset *preset)
{
	u32 divisor, x, y, scale;

	if (!size.x || !size.y || (size.x | size.y) & 1 ||
	    !source->crop_size.x || !source->crop_size.y ||
	    (source->crop_offset.x | source->crop_offset.y) & 1 ||
	    source->crop_size.x > 16384 || source->crop_size.y > 16384 ||
	    source->crop_offset.x > source->input_dim.x ||
	    source->crop_size.x > source->input_dim.x - source->crop_offset.x ||
	    source->crop_offset.y > source->input_dim.y ||
	    source->crop_size.y > source->input_dim.y - source->crop_offset.y)
		return false;

	divisor = gcd(size.x, size.y);
	x = size.x / divisor;
	y = size.y / divisor;
	scale = round_down(min(source->crop_size.x / x,
			       source->crop_size.y / y), 2);
	if (scale < divisor)
		return false;

	*preset = *source;
	preset->output_dim = size;
	preset->crop_size = (struct coord){ x * scale, y * scale };
	preset->crop_offset.x += round_down((source->crop_size.x - x * scale) / 2, 2);
	preset->crop_offset.y += round_down((source->crop_size.y - y * scale) / 2, 2);
	return true;
}

static unsigned int isp_append_size(struct isp_preset *presets, unsigned int num,
				    unsigned int sources, struct coord size)
{
	struct isp_preset candidate, best;
	u32 area, best_area = 0;

	for (unsigned int i = 0; i < num; i++)
		if (presets[i].output_dim.x == size.x &&
		    presets[i].output_dim.y == size.y)
			return num;

	/* Never use a generated size as evidence for another generated size. */
	for (unsigned int i = 0; i < sources; i++) {
		if (!isp_size_from_crop(&presets[i], size, &candidate))
			continue;
		area = candidate.crop_size.x * candidate.crop_size.y;
		if (area > best_area) {
			best = candidate;
			best_area = area;
		}
	}
	if (best_area)
		presets[num++] = best;
	return num;
}

static int isp_add_call_sizes(struct apple_isp *isp)
{
	unsigned int sources = isp->num_presets, num = sources;
	struct isp_preset *presets;
	struct isp_preset candidate;
	u32 square = 0;

	presets = devm_kcalloc(isp->dev, sources + ARRAY_SIZE(isp_call_sizes) + 1,
			       sizeof(*presets), GFP_KERNEL);
	if (!presets)
		return -ENOMEM;
	memcpy(presets, isp->presets, sources * sizeof(*presets));

	for (unsigned int i = 0; i < ARRAY_SIZE(isp_call_sizes); i++)
		num = isp_append_size(presets, num, sources, isp_call_sizes[i]);

	/* A smaller sensor can still offer a square without enlarging pixels. */
	for (unsigned int i = 0; i < sources; i++) {
		u32 side = round_down(min(presets[i].crop_size.x,
					  presets[i].crop_size.y), 2);

		if (isp_size_from_crop(&presets[i], (struct coord){ side, side }, &candidate))
			square = max(square, side);
	}
	num = isp_append_size(presets, num, sources, (struct coord){ square, square });
	isp->presets = presets;
	isp->num_presets = num;
	return 0;
}


int main(void){
	/* this laptop's running device tree: config 5, input 1920x2160, crop 0,0 1920x1080, output 1920x1080 */
	struct isp_preset one={0}; one.index=5; one.input_dim=(struct coord){1920,2160}; one.output_dim=(struct coord){1920,1080};
	one.crop_size=(struct coord){1920,1080};
	struct apple_isp i={.presets=&one,.num_presets=1};
	isp_add_call_sizes(&i); unsigned n=i.num_presets; struct isp_preset *first=i.presets;
	for(unsigned k=0;k<n;k++){struct isp_preset*p=&i.presets[k];printf("%ux%u from config %u, crop %u,%u %ux%u\n",p->output_dim.x,p->output_dim.y,p->index,p->crop_offset.x,p->crop_offset.y,p->crop_size.x,p->crop_size.y);}
	isp_add_call_sizes(&i);
	bool same=i.num_presets==n&&!memcmp(first,i.presets,n*sizeof(*first));
	printf("second run: %s\n",same?"nothing changes":"CHANGED");return !same;
}
