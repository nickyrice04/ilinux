/* vkqual: bounded offscreen Vulkan qualification scenes with exact CPU references.
 *
 * Usage: vkqual [--scene NAME|all] [--size cpu|smoke|full] [--inject flip|drop] [--list]
 *               [--selftest crash|hang|silent] [--timeout-ms N]
 * Prints one JSON line describing the device, then one JSON line per scene:
 *   {"scene":..,"status":"pass|fail|skip|timeout|error","ok":N,"bad":N,"first_bad":"..","hash":"..",...}
 * Exit 0 when every scene passed or was skipped, 1 when one failed, 3 on a setup error.
 *
 * Every output is compared with a CPU reference, exactly wherever the Vulkan spec fixes the result. Readback
 * memory is pre-filled with a sentinel so unwritten results cannot pass. --inject flip changes one byte of every
 * checked result after readback; --inject drop replaces one work submission of every scene by an empty one that
 * keeps its waits and signals (the shape of a silently dropped batch). Both must turn every checking scene into a
 * failure; the CPU self-test (qual.py cpu) asserts that.
 *
 * The scenes aim at what build 79 changes in the kernel for the M5 (G17C): submission ordering through barriers
 * across separate submissions, timeline semaphores across queues, a burst beyond the kernel's ~2048 pending jobs
 * per queue (SUBMIT sleeps on 79), timestamps, renders large enough for partial renders, MSAA resolve, copies and
 * indirect dispatch. Build: ./build.sh (loads libvulkan.so.1 at run time).
 */
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <dlfcn.h>
#include <math.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "gen/shaders.h"

#define ARRAY_LEN(a) (sizeof(a) / sizeof((a)[0]))
#define SENTINEL 0xA5u

/* ------------------------------------------------------------------ function loading */
#define FNS_G(X) X(vkCreateInstance) X(vkEnumerateInstanceVersion)
#define FNS_I(X)                                                                                              \
   X(vkEnumeratePhysicalDevices) X(vkGetPhysicalDeviceProperties2) X(vkGetPhysicalDeviceQueueFamilyProperties) \
   X(vkGetPhysicalDeviceMemoryProperties) X(vkGetPhysicalDeviceFeatures2) X(vkCreateDevice)                    \
   X(vkGetDeviceProcAddr) X(vkGetPhysicalDeviceFormatProperties) X(vkEnumerateDeviceExtensionProperties)
#define FNS_D(X)                                                                                              \
   X(vkGetDeviceQueue) X(vkDeviceWaitIdle) X(vkCreateBuffer) X(vkGetBufferMemoryRequirements)                 \
   X(vkAllocateMemory) X(vkBindBufferMemory) X(vkMapMemory) X(vkCreateImage) X(vkGetImageMemoryRequirements)   \
   X(vkBindImageMemory) X(vkCreateImageView) X(vkCreateShaderModule) X(vkCreateDescriptorSetLayout)            \
   X(vkCreatePipelineLayout) X(vkCreateComputePipelines) X(vkCreateGraphicsPipelines)                          \
   X(vkCreateDescriptorPool) X(vkAllocateDescriptorSets) X(vkUpdateDescriptorSets) X(vkCreateCommandPool)      \
   X(vkAllocateCommandBuffers) X(vkBeginCommandBuffer) X(vkEndCommandBuffer) X(vkCmdBindPipeline)              \
   X(vkCmdBindDescriptorSets) X(vkCmdPushConstants) X(vkCmdDispatch) X(vkCmdDispatchIndirect)                  \
   X(vkCmdPipelineBarrier2) X(vkCmdBeginRendering) X(vkCmdEndRendering) X(vkCmdDraw) X(vkCmdSetViewport)       \
   X(vkCmdSetScissor) X(vkCmdCopyImageToBuffer) X(vkCmdCopyBufferToImage) X(vkCmdCopyBuffer)                   \
   X(vkCmdCopyImage) X(vkCmdFillBuffer) X(vkCmdUpdateBuffer) X(vkCmdBlitImage) X(vkCmdWriteTimestamp2)         \
   X(vkCmdResetQueryPool) X(vkCreateQueryPool) X(vkGetQueryPoolResults) X(vkQueueSubmit2) X(vkCreateFence)     \
   X(vkWaitForFences) X(vkCreateSemaphore) X(vkWaitSemaphores) X(vkSignalSemaphore)                            \
   X(vkGetSemaphoreCounterValue) X(vkResetCommandPool)

#define DECL(n) static PFN_##n n;
FNS_G(DECL)
FNS_I(DECL)
FNS_D(DECL)
static PFN_vkGetInstanceProcAddr gipa;

/* ------------------------------------------------------------------ state */
static VkInstance inst;
static VkPhysicalDevice pdev;
static VkDevice dev;
static VkPhysicalDeviceMemoryProperties memprops;
static VkPhysicalDeviceProperties2 props = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2};
static VkPhysicalDeviceVulkan12Properties props12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_PROPERTIES};
static uint32_t gfam, cfam = UINT32_MAX, gcount;
static VkQueue q0, q1;             /* q1: second queue (compute family or second graphics queue) or q0 */
static const char *q1mode = "same";
static VkCommandPool pool0, pool1;
static VkDescriptorPool dpool;
static VkDescriptorSetLayout dsl;
static VkPipelineLayout plc;      /* one storage buffer + 16 bytes of push constants */
static VkPipelineLayout plg;      /* graphics: one storage buffer + 32 bytes */
static const char *inject = "";
static int timeout_ms = 5000;
static int size_level = 1;         /* 0 cpu, 1 smoke, 2 full */
static unsigned submit_count, drop_at = UINT32_MAX;

/* ------------------------------------------------------------------ scene result */
struct scene {
   const char *name;
   const char *status;
   unsigned ok, bad;
   char first_bad[256];
   char extra[1024];
   size_t extra_len;
   uint64_t hash;
   int have_hash;
};
static struct scene *cur;

static void check(int cond, const char *fmt, ...)
{
   if (cond) {
      cur->ok++;
      return;
   }
   if (!cur->bad++) {
      va_list ap;
      va_start(ap, fmt);
      vsnprintf(cur->first_bad, sizeof(cur->first_bad), fmt, ap);
      va_end(ap);
   }
}

static void extra(const char *fmt, ...)
{
   va_list ap;
   va_start(ap, fmt);
   int n = vsnprintf(cur->extra + cur->extra_len, sizeof(cur->extra) - cur->extra_len, fmt, ap);
   va_end(ap);
   if (n > 0 && cur->extra_len + n < sizeof(cur->extra))
      cur->extra_len += n;
}

static uint64_t fnv(uint64_t h, const void *p, size_t n)
{
   const uint8_t *b = p;
   for (size_t i = 0; i < n; i++)
      h = (h ^ b[i]) * 0x100000001b3ull;
   return h;
}

static void hash_add(const void *p, size_t n)
{
   if (!cur->have_hash)
      cur->hash = 0xcbf29ce484222325ull;
   cur->hash = fnv(cur->hash, p, n);
   cur->have_hash = 1;
}

/* After readback, before comparison: the flip control changes one byte in the middle of a checked result. */
static void tamper(void *p, size_t n)
{
   if (!strcmp(inject, "flip") && n)
      ((uint8_t *)p)[n / 2] ^= 0x5a;
}

static double now_ms(void)
{
   struct timespec t;
   clock_gettime(CLOCK_MONOTONIC, &t);
   return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static void jstr(FILE *f, const char *s)
{
   fputc('"', f);
   for (; *s; s++) {
      if (*s == '"' || *s == '\\')
         fputc('\\', f);
      if ((unsigned char)*s >= 0x20)
         fputc(*s, f);
   }
   fputc('"', f);
}

#define VK(x)                                                                                                 \
   do {                                                                                                       \
      VkResult r_ = (x);                                                                                      \
      if (r_ != VK_SUCCESS) {                                                                                 \
         fprintf(stderr, "vkqual: %s failed: %d (line %d)\n", #x, r_, __LINE__);                              \
         fail_setup(#x, r_);                                                                                  \
      }                                                                                                       \
   } while (0)

static void fail_setup(const char *what, VkResult r)
{
   printf("{\"scene\":");
   jstr(stdout, cur ? cur->name : "setup");
   printf(",\"status\":\"%s\",\"error\":", r == VK_ERROR_DEVICE_LOST ? "device-lost" : "error");
   jstr(stdout, what);
   printf(",\"vkresult\":%d}\n", r);
   fflush(stdout);
   exit(3);
}

/* ------------------------------------------------------------------ helpers */
struct buf {
   VkBuffer b;
   VkDeviceMemory m;
   void *p;
   VkDeviceSize n;
};
struct img {
   VkImage i;
   VkImageView v;
   VkFormat f;
   uint32_t w, h;
};

static uint32_t memtype(uint32_t bits, VkMemoryPropertyFlags want, VkMemoryPropertyFlags prefer)
{
   for (int pass = 0; pass < 2; pass++)
      for (uint32_t i = 0; i < memprops.memoryTypeCount; i++) {
         VkMemoryPropertyFlags f = memprops.memoryTypes[i].propertyFlags;
         if ((bits & (1u << i)) && (f & want) == want && (pass || (f & prefer) == prefer))
            return i;
      }
   fail_setup("no memory type", VK_ERROR_UNKNOWN);
   return 0;
}

static struct buf mkbuf(VkDeviceSize n, VkBufferUsageFlags usage)
{
   struct buf r = {.n = n};
   uint32_t fams[2] = {gfam, cfam};
   VkBufferCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = n, .usage = usage,
                            .sharingMode = cfam != UINT32_MAX ? VK_SHARING_MODE_CONCURRENT : VK_SHARING_MODE_EXCLUSIVE,
                            .queueFamilyIndexCount = cfam != UINT32_MAX ? 2 : 0, .pQueueFamilyIndices = fams};
   VK(vkCreateBuffer(dev, &ci, NULL, &r.b));
   VkMemoryRequirements mr;
   vkGetBufferMemoryRequirements(dev, r.b, &mr);
   VkMemoryAllocateInfo ai = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = mr.size,
                              .memoryTypeIndex = memtype(mr.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
                                                         VK_MEMORY_PROPERTY_HOST_COHERENT_BIT,
                                                         VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT)};
   VK(vkAllocateMemory(dev, &ai, NULL, &r.m));
   VK(vkBindBufferMemory(dev, r.b, r.m, 0));
   VK(vkMapMemory(dev, r.m, 0, VK_WHOLE_SIZE, 0, &r.p));
   memset(r.p, SENTINEL, n);
   return r;
}

static struct img mkimg(VkFormat f, uint32_t w, uint32_t h, VkSampleCountFlagBits s, VkImageUsageFlags usage,
                        VkImageAspectFlags aspect)
{
   struct img r = {.f = f, .w = w, .h = h};
   VkImageCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D, .format = f,
                           .extent = {w, h, 1}, .mipLevels = 1, .arrayLayers = 1, .samples = s,
                           .tiling = VK_IMAGE_TILING_OPTIMAL, .usage = usage,
                           .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED};
   VK(vkCreateImage(dev, &ci, NULL, &r.i));
   VkMemoryRequirements mr;
   vkGetImageMemoryRequirements(dev, r.i, &mr);
   VkMemoryAllocateInfo ai = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = mr.size,
                              .memoryTypeIndex = memtype(mr.memoryTypeBits, 0, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT)};
   VkDeviceMemory m;
   VK(vkAllocateMemory(dev, &ai, NULL, &m));
   VK(vkBindImageMemory(dev, r.i, m, 0));
   if (!(usage & (VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT |
                  VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_STORAGE_BIT)))
      return r;   /* transfer-only images have no view (VUID-VkImageViewCreateInfo-image-04441) */
   VkImageViewCreateInfo vi = {.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = r.i,
                               .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = f,
                               .subresourceRange = {aspect, 0, 1, 0, 1}};
   VK(vkCreateImageView(dev, &vi, NULL, &r.v));
   return r;
}

static VkCommandBuffer cmd(VkCommandPool p)
{
   VkCommandBufferAllocateInfo ai = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = p,
                                     .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1};
   VkCommandBuffer c;
   VK(vkAllocateCommandBuffers(dev, &ai, &c));
   VkCommandBufferBeginInfo bi = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
                                  .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
   VK(vkBeginCommandBuffer(c, &bi));
   return c;
}

/* A full memory barrier: everything before, against everything after (also across earlier submissions on the
 * same queue, whose commands are in the first synchronization scope). */
static void barrier(VkCommandBuffer c)
{
   if (!strcmp(inject, "nobarrier"))
      return;   /* control for the synchronization validator: results may still look right on a serial CPU driver */
   VkMemoryBarrier2 mb = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER_2,
                          .srcStageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT,
                          .srcAccessMask = VK_ACCESS_2_MEMORY_WRITE_BIT,
                          .dstStageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT,
                          .dstAccessMask = VK_ACCESS_2_MEMORY_READ_BIT | VK_ACCESS_2_MEMORY_WRITE_BIT};
   VkDependencyInfo di = {.sType = VK_STRUCTURE_TYPE_DEPENDENCY_INFO, .memoryBarrierCount = 1,
                          .pMemoryBarriers = &mb};
   vkCmdPipelineBarrier2(c, &di);
}

static void layout(VkCommandBuffer c, VkImage i, VkImageAspectFlags aspect, VkImageLayout from, VkImageLayout to)
{
   VkImageMemoryBarrier2 b = {.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER_2,
                              .srcStageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT,
                              .srcAccessMask = VK_ACCESS_2_MEMORY_WRITE_BIT,
                              .dstStageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT,
                              .dstAccessMask = VK_ACCESS_2_MEMORY_READ_BIT | VK_ACCESS_2_MEMORY_WRITE_BIT,
                              .oldLayout = from, .newLayout = to,
                              .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                              .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .image = i,
                              .subresourceRange = {aspect, 0, 1, 0, 1}};
   VkDependencyInfo di = {.sType = VK_STRUCTURE_TYPE_DEPENDENCY_INFO, .imageMemoryBarrierCount = 1,
                          .pImageMemoryBarriers = &b};
   vkCmdPipelineBarrier2(c, &di);
}

/* Submit with optional timeline wait/signal and fence. The drop control replaces submission number drop_at of
 * the scene by an empty one that keeps its waits and signals. */
static void submit(VkQueue q, VkCommandBuffer c, VkSemaphore tl, uint64_t wait, uint64_t signal, VkFence f)
{
   VkCommandBufferSubmitInfo cs = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_SUBMIT_INFO, .commandBuffer = c};
   VkSemaphoreSubmitInfo ws = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_SUBMIT_INFO, .semaphore = tl, .value = wait,
                               .stageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT};
   VkSemaphoreSubmitInfo ss = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_SUBMIT_INFO, .semaphore = tl, .value = signal,
                               .stageMask = VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT};
   int dropped = !strcmp(inject, "drop") && submit_count == drop_at;
   submit_count++;
   VkSubmitInfo2 si = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO_2,
                       .waitSemaphoreInfoCount = tl && wait ? 1 : 0, .pWaitSemaphoreInfos = &ws,
                       .commandBufferInfoCount = dropped ? 0 : 1, .pCommandBufferInfos = &cs,
                       .signalSemaphoreInfoCount = tl && signal ? 1 : 0, .pSignalSemaphoreInfos = &ss};
   VK(vkQueueSubmit2(q, 1, &si, f));
}

static VkFence fence(void)
{
   VkFenceCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
   VkFence f;
   VK(vkCreateFence(dev, &ci, NULL, &f));
   return f;
}

/* Wait for a fence; a timeout ends the scene (the device may be stuck) and the process. */
static int wait_fence(VkFence f, int ms)
{
   VkResult r = vkWaitForFences(dev, 1, &f, VK_TRUE, (uint64_t)ms * 1000000ull);
   if (r == VK_TIMEOUT) {
      cur->status = "timeout";
      return 0;
   }
   if (r != VK_SUCCESS)
      fail_setup("vkWaitForFences", r);
   return 1;
}

static void run_once(VkQueue q, VkCommandBuffer c, int ms)
{
   VK(vkEndCommandBuffer(c));
   VkFence f = fence();
   submit(q, c, VK_NULL_HANDLE, 0, 0, f);
   wait_fence(f, ms);
}

static VkShaderModule shader(const uint32_t *code, size_t n)
{
   VkShaderModuleCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = n,
                                  .pCode = code};
   VkShaderModule m;
   VK(vkCreateShaderModule(dev, &ci, NULL, &m));
   return m;
}
#define SHADER(x) shader(x, sizeof(x))

static VkPipeline compute(VkShaderModule m)
{
   VkComputePipelineCreateInfo ci = {
      .sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
      .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_COMPUTE_BIT,
                .module = m, .pName = "main"},
      .layout = plc};
   VkPipeline p;
   VK(vkCreateComputePipelines(dev, VK_NULL_HANDLE, 1, &ci, NULL, &p));
   return p;
}

enum blend { BLEND_NONE, BLEND_ADD };
static VkPipeline graphics(VkShaderModule vs, VkShaderModule fs, VkFormat cf, VkFormat df,
                           VkSampleCountFlagBits samples, enum blend blend, int depth)
{
   VkPipelineShaderStageCreateInfo st[2] = {
      {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_VERTEX_BIT,
       .module = vs, .pName = "main"},
      {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_FRAGMENT_BIT,
       .module = fs, .pName = "main"}};
   VkPipelineVertexInputStateCreateInfo vi = {.sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
   VkPipelineInputAssemblyStateCreateInfo ia = {.sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
                                                .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
   VkPipelineViewportStateCreateInfo vp = {.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO,
                                           .viewportCount = 1, .scissorCount = 1};
   VkPipelineRasterizationStateCreateInfo rs = {.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO,
                                                .polygonMode = VK_POLYGON_MODE_FILL,
                                                .cullMode = VK_CULL_MODE_NONE, .lineWidth = 1.0f};
   VkPipelineMultisampleStateCreateInfo ms = {.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO,
                                              .rasterizationSamples = samples};
   VkPipelineDepthStencilStateCreateInfo ds = {.sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO,
                                               .depthTestEnable = depth, .depthWriteEnable = depth,
                                               .depthCompareOp = VK_COMPARE_OP_LESS};
   VkPipelineColorBlendAttachmentState ba = {.blendEnable = blend == BLEND_ADD,
                                             .srcColorBlendFactor = VK_BLEND_FACTOR_ONE,
                                             .dstColorBlendFactor = VK_BLEND_FACTOR_ONE,
                                             .colorBlendOp = VK_BLEND_OP_ADD,
                                             .srcAlphaBlendFactor = VK_BLEND_FACTOR_ONE,
                                             .dstAlphaBlendFactor = VK_BLEND_FACTOR_ONE,
                                             .alphaBlendOp = VK_BLEND_OP_ADD, .colorWriteMask = 0xf};
   VkPipelineColorBlendStateCreateInfo cb = {.sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO,
                                             .attachmentCount = 1, .pAttachments = &ba};
   VkDynamicState dyn[2] = {VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR};
   VkPipelineDynamicStateCreateInfo dy = {.sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO,
                                          .dynamicStateCount = 2, .pDynamicStates = dyn};
   VkPipelineRenderingCreateInfo ri = {.sType = VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO,
                                       .colorAttachmentCount = 1, .pColorAttachmentFormats = &cf,
                                       .depthAttachmentFormat = df};
   VkGraphicsPipelineCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, .pNext = &ri,
                                      .stageCount = 2, .pStages = st, .pVertexInputState = &vi,
                                      .pInputAssemblyState = &ia, .pViewportState = &vp, .pRasterizationState = &rs,
                                      .pMultisampleState = &ms, .pDepthStencilState = &ds, .pColorBlendState = &cb,
                                      .pDynamicState = &dy, .layout = plg};
   VkPipeline p;
   VK(vkCreateGraphicsPipelines(dev, VK_NULL_HANDLE, 1, &ci, NULL, &p));
   return p;
}

static VkDescriptorSet dset(struct buf *b)
{
   VkDescriptorSetAllocateInfo ai = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
                                     .descriptorPool = dpool, .descriptorSetCount = 1, .pSetLayouts = &dsl};
   VkDescriptorSet s;
   VK(vkAllocateDescriptorSets(dev, &ai, &s));
   VkDescriptorBufferInfo bi = {b->b, 0, VK_WHOLE_SIZE};
   VkWriteDescriptorSet w = {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = s, .descriptorCount = 1,
                             .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo = &bi};
   vkUpdateDescriptorSets(dev, 1, &w, 0, NULL);
   return s;
}

static void begin_render(VkCommandBuffer c, struct img *color, struct img *depth, struct img *resolve,
                         const float clear[4])
{
   VkRenderingAttachmentInfo ca = {.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO, .imageView = color->v,
                                   .imageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
                                   .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR,
                                   .storeOp = VK_ATTACHMENT_STORE_OP_STORE};
   memcpy(ca.clearValue.color.float32, clear, 16);
   if (resolve) {
      ca.resolveMode = VK_RESOLVE_MODE_AVERAGE_BIT;
      ca.resolveImageView = resolve->v;
      ca.resolveImageLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
   }
   VkRenderingAttachmentInfo da = {.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO,
                                   .imageView = depth ? depth->v : VK_NULL_HANDLE,
                                   .imageLayout = VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
                                   .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR, .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
                                   .clearValue = {.depthStencil = {1.0f, 0}}};
   VkRenderingInfo ri = {.sType = VK_STRUCTURE_TYPE_RENDERING_INFO, .renderArea = {{0, 0}, {color->w, color->h}},
                         .layerCount = 1, .colorAttachmentCount = 1, .pColorAttachments = &ca,
                         .pDepthAttachment = depth ? &da : NULL};
   vkCmdBeginRendering(c, &ri);
   VkViewport v = {0, 0, (float)color->w, (float)color->h, 0, 1};
   VkRect2D s = {{0, 0}, {color->w, color->h}};
   vkCmdSetViewport(c, 0, 1, &v);
   vkCmdSetScissor(c, 0, 1, &s);
}

static void copy_out(VkCommandBuffer c, struct img *im, VkImageAspectFlags aspect, struct buf *dst)
{
   VkBufferImageCopy r = {.imageSubresource = {aspect, 0, 0, 1}, .imageExtent = {im->w, im->h, 1}};
   vkCmdCopyImageToBuffer(c, im->i, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, dst->b, 1, &r);
}

static uint32_t mixu(uint32_t x)
{
   x ^= x >> 16;
   x *= 0x7feb352du;
   x ^= x >> 15;
   x *= 0x846ca68bu;
   x ^= x >> 16;
   return x;
}

static void chain_ref(uint32_t *v, uint32_t n, uint32_t step)
{
   for (uint32_t i = 0; i < n; i++)
      v[i] = mixu(v[i] + step * 0x9e3779b9u + i);
}

static void compare_u32(const uint32_t *got, const uint32_t *want, uint32_t n, const char *what)
{
   uint32_t bad = 0, first = 0;
   for (uint32_t i = 0; i < n; i++)
      if (got[i] != want[i] && !bad++)
         first = i;
   check(!bad, "%s: %u of %u words wrong, first at %u (got %08x want %08x)", what, bad, n, first,
         bad ? got[first] : 0, bad ? want[first] : 0);
}

/* ------------------------------------------------------------------ scenes */
static VkPipeline p_chain, p_serial, p_indirect;

/* 8 submissions of 8 dependent chain steps; each submission starts with a barrier, so its steps are ordered after
 * every earlier submission on the queue. */
static void sc_compute_chain(void)
{
   uint32_t n = size_level == 0 ? 1u << 16 : size_level == 1 ? 1u << 20 : 1u << 22;
   struct buf b = mkbuf(n * 4ull, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
   uint32_t *ref = malloc(n * 4ull);
   for (uint32_t i = 0; i < n; i++)
      ref[i] = ((uint32_t *)b.p)[i] = i * 2654435761u;
   VkDescriptorSet s = dset(&b);
   VkFence f = fence();
   double t0 = now_ms();
   for (uint32_t sub = 0, step = 0; sub < 8; sub++) {
      VkCommandBuffer c = cmd(pool0);
      barrier(c);
      vkCmdBindPipeline(c, VK_PIPELINE_BIND_POINT_COMPUTE, p_chain);
      vkCmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_COMPUTE, plc, 0, 1, &s, 0, NULL);
      for (uint32_t k = 0; k < 8; k++, step++) {
         uint32_t pc[2] = {step, n};
         vkCmdPushConstants(c, plc, VK_SHADER_STAGE_ALL, 0, 8, pc);
         vkCmdDispatch(c, (n + 255) / 256, 1, 1);
         barrier(c);
      }
      VK(vkEndCommandBuffer(c));
      submit(q0, c, VK_NULL_HANDLE, 0, 0, sub == 7 ? f : VK_NULL_HANDLE);
   }
   if (!wait_fence(f, timeout_ms))
      return;
   double t1 = now_ms();
   for (uint32_t step = 0; step < 64; step++)
      chain_ref(ref, n, step);
   tamper(b.p, n * 4ull);
   compare_u32(b.p, ref, n, "chain");
   hash_add(b.p, n * 4ull);
   extra(",\"n\":%u,\"steps\":64,\"submissions\":8,\"gpu_wall_ms\":%.3f", n, t1 - t0);
}

/* Thousands of separate submissions of a single-invocation serial step, without waiting in between. */
static void sc_burst(void)
{
   uint32_t n = size_level == 2 ? 6000 : 3000;
   struct buf b = mkbuf((2ull + n) * 4, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
   uint32_t *d = b.p;
   d[0] = 0;
   d[1] = 0x12345678u;
   VkDescriptorSet s = dset(&b);
   VkCommandBuffer *cbs = malloc(sizeof(*cbs) * n);
   VkCommandBufferAllocateInfo ai = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = pool0,
                                     .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = n};
   VK(vkAllocateCommandBuffers(dev, &ai, cbs));
   for (uint32_t i = 0; i < n; i++) {
      VkCommandBufferBeginInfo bi = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
                                     .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
      VK(vkBeginCommandBuffer(cbs[i], &bi));
      barrier(cbs[i]);
      vkCmdBindPipeline(cbs[i], VK_PIPELINE_BIND_POINT_COMPUTE, p_serial);
      vkCmdBindDescriptorSets(cbs[i], VK_PIPELINE_BIND_POINT_COMPUTE, plc, 0, 1, &s, 0, NULL);
      uint32_t pc[2] = {i * 0x27d4eb2du, n};
      vkCmdPushConstants(cbs[i], plc, VK_SHADER_STAGE_ALL, 0, 8, pc);
      vkCmdDispatch(cbs[i], 1, 1, 1);
      VK(vkEndCommandBuffer(cbs[i]));
   }
   VkFence f = fence();
   double *lat = malloc(sizeof(double) * n), t0 = now_ms();
   for (uint32_t i = 0; i < n; i++) {
      double a = now_ms();
      submit(q0, cbs[i], VK_NULL_HANDLE, 0, 0, i == n - 1 ? f : VK_NULL_HANDLE);
      lat[i] = now_ms() - a;
   }
   double t1 = now_ms();
   if (!wait_fence(f, timeout_ms * 6))
      return;
   double t2 = now_ms();
   uint32_t h = 0x12345678u, *trace = malloc(n * 4ull);
   for (uint32_t c = 0; c < n; c++) {
      h = mixu(h ^ (c * 0x85ebca6bu) ^ (c * 0x27d4eb2du));
      trace[c] = h;
   }
   tamper(d, (2ull + n) * 4);
   check(d[0] == n, "burst: counter %u, want %u", d[0], n);
   check(d[1] == h, "burst: final hash %08x, want %08x", d[1], h);
   compare_u32(d + 2, trace, n, "burst trace");
   hash_add(d, (2ull + n) * 4);
   double mx = 0, sum = 0;
   uint32_t slow = 0;
   for (uint32_t i = 0; i < n; i++) {
      mx = lat[i] > mx ? lat[i] : mx;
      sum += lat[i];
      slow += lat[i] > 1.0;
   }
   extra(",\"submits\":%u,\"submit_ms_total\":%.3f,\"submit_ms_max\":%.3f,\"submit_ms_mean\":%.4f,"
         "\"submits_over_1ms\":%u,\"drain_ms\":%.3f",
         n, t1 - t0, mx, sum / n, slow, t2 - t1);
}

/* A dependency chain that alternates between two queues through one timeline semaphore. The first step waits on
 * a value the host signals only after every step has been submitted (wait-before-signal). */
static void sc_cross_queue(void)
{
   uint32_t n = size_level == 0 ? 1u << 14 : 1u << 16, steps = 32;
   struct buf b = mkbuf(n * 4ull, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
   uint32_t *ref = malloc(n * 4ull);
   for (uint32_t i = 0; i < n; i++)
      ref[i] = ((uint32_t *)b.p)[i] = i ^ 0x5bd1e995u;
   VkDescriptorSet s = dset(&b);
   VkSemaphoreTypeCreateInfo tci = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO,
                                    .semaphoreType = VK_SEMAPHORE_TYPE_TIMELINE};
   VkSemaphoreCreateInfo sci = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, .pNext = &tci};
   VkSemaphore tl;
   VK(vkCreateSemaphore(dev, &sci, NULL, &tl));
   double t0 = now_ms();
   for (uint32_t k = 0; k < steps; k++) {
      VkCommandBuffer c = cmd(k & 1 ? pool1 : pool0);
      barrier(c);
      vkCmdBindPipeline(c, VK_PIPELINE_BIND_POINT_COMPUTE, p_chain);
      vkCmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_COMPUTE, plc, 0, 1, &s, 0, NULL);
      uint32_t pc[2] = {k, n};
      vkCmdPushConstants(c, plc, VK_SHADER_STAGE_ALL, 0, 8, pc);
      vkCmdDispatch(c, (n + 255) / 256, 1, 1);
      barrier(c);
      VK(vkEndCommandBuffer(c));
      submit(k & 1 ? q1 : q0, c, tl, k + 1, k + 2, VK_NULL_HANDLE);
   }
   uint64_t early = 0;
   VK(vkGetSemaphoreCounterValue(dev, tl, &early));
   check(early == 0, "cross_queue: timeline advanced to %llu before the host signal", (unsigned long long)early);
   VkSemaphoreSignalInfo sg = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_SIGNAL_INFO, .semaphore = tl, .value = 1};
   VK(vkSignalSemaphore(dev, &sg));
   uint64_t want = steps + 1;
   VkSemaphoreWaitInfo wi = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_WAIT_INFO, .semaphoreCount = 1,
                             .pSemaphores = &tl, .pValues = &want};
   VkResult r = vkWaitSemaphores(dev, &wi, (uint64_t)timeout_ms * 1000000ull);
   if (r == VK_TIMEOUT) {
      cur->status = "timeout";
      return;
   }
   if (r != VK_SUCCESS)
      fail_setup("vkWaitSemaphores", r);
   double t1 = now_ms();
   VK(vkDeviceWaitIdle(dev));
   for (uint32_t k = 0; k < steps; k++)
      chain_ref(ref, n, k);
   tamper(b.p, n * 4ull);
   compare_u32(b.p, ref, n, "cross-queue chain");
   hash_add(b.p, n * 4ull);
   extra(",\"n\":%u,\"steps\":%u,\"second_queue\":\"%s\",\"gpu_wall_ms\":%.3f", n, steps, q1mode, t1 - t0);
}

/* Timestamps around compute, a render and a copy in three submissions on one queue. */
static VkPipeline p_rect;
static void sc_timestamps(void)
{
   uint32_t fams = 0;
   vkGetPhysicalDeviceQueueFamilyProperties(pdev, &fams, NULL);
   VkQueueFamilyProperties qf[16];
   fams = fams > 16 ? 16 : fams;
   vkGetPhysicalDeviceQueueFamilyProperties(pdev, &fams, qf);
   if (!qf[gfam].timestampValidBits) {
      cur->status = "skip";
      extra(",\"reason\":\"no timestamps on the queue\"");
      return;
   }
   uint32_t n = size_level == 0 ? 1u << 16 : 1u << 20;
   struct buf b = mkbuf(n * 4ull, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT | VK_BUFFER_USAGE_TRANSFER_SRC_BIT |
                                      VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   struct buf b2 = mkbuf(n * 4ull, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   VkDescriptorSet s = dset(&b);
   VkQueryPoolCreateInfo qi = {.sType = VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO,
                               .queryType = VK_QUERY_TYPE_TIMESTAMP, .queryCount = 6};
   VkQueryPool qp;
   VK(vkCreateQueryPool(dev, &qi, NULL, &qp));
   struct img col = mkimg(VK_FORMAT_R8G8B8A8_UNORM, 256, 256, VK_SAMPLE_COUNT_1_BIT,
                          VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT, VK_IMAGE_ASPECT_COLOR_BIT);
   struct buf rects = mkbuf(64 * 32, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
   uint32_t *rr = rects.p;
   for (int i = 0; i < 64; i++) {
      uint32_t x = (i * 37) % 200, y = (i * 53) % 200;
      uint32_t q[8] = {x, y, x + 56, y + 56, 0, 0xff000000u | (uint32_t)i * 0x030507u, 0, 0};
      float z = 0.5f;
      memcpy(&q[4], &z, 4);
      memcpy(rr + i * 8, q, 32);
   }
   VkDescriptorSet rs = dset(&rects);
   VkFence f = fence();
   VkCommandBuffer c[3];
   for (int k = 0; k < 3; k++) {
      c[k] = cmd(pool0);
      if (!k)
         vkCmdResetQueryPool(c[k], qp, 0, 6);
      barrier(c[k]);
      vkCmdWriteTimestamp2(c[k], VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT, qp, 2 * k);
      if (k == 0) {
         vkCmdBindPipeline(c[k], VK_PIPELINE_BIND_POINT_COMPUTE, p_chain);
         vkCmdBindDescriptorSets(c[k], VK_PIPELINE_BIND_POINT_COMPUTE, plc, 0, 1, &s, 0, NULL);
         for (uint32_t st = 0; st < 16; st++) {
            uint32_t pc[2] = {st, n};
            vkCmdPushConstants(c[k], plc, VK_SHADER_STAGE_ALL, 0, 8, pc);
            vkCmdDispatch(c[k], (n + 255) / 256, 1, 1);
            barrier(c[k]);
         }
      } else if (k == 1) {
         layout(c[k], col.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED,
                VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
         const float clear[4] = {0, 0, 0, 1};
         begin_render(c[k], &col, NULL, NULL, clear);
         vkCmdBindPipeline(c[k], VK_PIPELINE_BIND_POINT_GRAPHICS, p_rect);
         vkCmdBindDescriptorSets(c[k], VK_PIPELINE_BIND_POINT_GRAPHICS, plg, 0, 1, &rs, 0, NULL);
         float pc[4] = {256, 256, 0, 0};
         vkCmdPushConstants(c[k], plg, VK_SHADER_STAGE_ALL, 0, 16, pc);
         vkCmdDraw(c[k], 6, 64, 0, 0);
         vkCmdEndRendering(c[k]);
      } else {
         VkBufferCopy r = {0, 0, n * 4ull};
         vkCmdCopyBuffer(c[k], b.b, b2.b, 1, &r);
      }
      barrier(c[k]);
      vkCmdWriteTimestamp2(c[k], VK_PIPELINE_STAGE_2_ALL_COMMANDS_BIT, qp, 2 * k + 1);
      VK(vkEndCommandBuffer(c[k]));
   }
   double t0 = now_ms();
   for (int k = 0; k < 3; k++)
      submit(q0, c[k], VK_NULL_HANDLE, 0, 0, k == 2 ? f : VK_NULL_HANDLE);
   if (!wait_fence(f, timeout_ms))
      return;
   double t1 = now_ms();
   /* No WAIT_BIT: the fence has signalled, so every executed stamp is available; a stamp whose work never ran
    * must show as unavailable instead of blocking (a dropped batch can leave a query unsubmitted). */
   uint64_t qr[12], ts[6];
   memset(qr, SENTINEL, sizeof(qr));
   VkResult r = vkGetQueryPoolResults(dev, qp, 0, 6, sizeof(qr), qr, 16,
                                      VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WITH_AVAILABILITY_BIT);
   check(r == VK_SUCCESS, "timestamps: vkGetQueryPoolResults %d (stamps not available after the fence)", r);
   for (int i = 0; i < 6; i++) {
      ts[i] = qr[2 * i];
      check(qr[2 * i + 1] == 1, "timestamps: stamp %d unavailable after the fence", i);
   }
   if (!strcmp(inject, "flip"))
      ts[3] ^= 1ull << 40;   /* a corrupted stamp must break ordering or the span */
   double period = props.properties.limits.timestampPeriod;
   for (int i = 0; i < 6; i++)
      check(ts[i] != 0 && ts[i] != 0xA5A5A5A5A5A5A5A5ull, "timestamps: stamp %d not written", i);
   for (int i = 1; i < 6; i++)
      check(ts[i] >= ts[i - 1], "timestamps: stamp %d (%llu) before stamp %d (%llu)", i,
            (unsigned long long)ts[i], i - 1, (unsigned long long)ts[i - 1]);
   double span = (double)(ts[5] - ts[0]) * period / 1e6;
   double compute_ms = (double)(ts[1] - ts[0]) * period / 1e6;
   check(span <= (t1 - t0) + 2.0, "timestamps: GPU span %.3f ms longer than the host's %.3f ms", span, t1 - t0);
   check(ts[1] > ts[0], "timestamps: 16 compute steps took no time");
   extra(",\"period_ns\":%.4f,\"gpu_span_ms\":%.4f,\"compute_ms\":%.4f,\"render_ms\":%.4f,\"copy_ms\":%.4f,"
         "\"host_ms\":%.3f",
         period, span, compute_ms, (double)(ts[3] - ts[2]) * period / 1e6, (double)(ts[5] - ts[4]) * period / 1e6,
         t1 - t0);
}

/* 200 depth-tested rectangles with whole-pixel edges into RGBA8 + D32F; exact colour and depth. */
static void sc_render_rects(void)
{
   const uint32_t W = 256, H = 192, N = 200;
   struct img col = mkimg(VK_FORMAT_R8G8B8A8_UNORM, W, H, VK_SAMPLE_COUNT_1_BIT,
                          VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
                          VK_IMAGE_ASPECT_COLOR_BIT);
   struct img dep = mkimg(VK_FORMAT_D32_SFLOAT, W, H, VK_SAMPLE_COUNT_1_BIT,
                          VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
                          VK_IMAGE_ASPECT_DEPTH_BIT);
   struct buf rects = mkbuf(N * 32ull, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
   struct buf oc = mkbuf(W * H * 4ull, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   struct buf od = mkbuf(W * H * 4ull, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   uint32_t *rc = malloc(W * H * 4ull);
   float *rd = calloc(W * H, 4);
   uint32_t clearc = 0x40302010u;
   for (uint32_t i = 0; i < W * H; i++)
      rc[i] = clearc, rd[i] = 1.0f;
   uint32_t seed = 1;
   for (uint32_t i = 0; i < N; i++) {
      seed = mixu(seed + i);
      uint32_t x0 = seed % W, y0 = (seed >> 8) % H;
      uint32_t x1 = x0 + 1 + (seed >> 16) % 64, y1 = y0 + 1 + (seed >> 22) % 48;
      x1 = x1 > W ? W : x1, y1 = y1 > H ? H : y1;
      float z = (float)((seed >> 3) % 1000) / 1024.0f;   /* exact in binary */
      uint32_t rgba = mixu(seed) | 0xff000000u;
      uint32_t q[8] = {x0, y0, x1, y1, 0, rgba, 0, 0};
      memcpy(&q[4], &z, 4);
      memcpy((uint32_t *)rects.p + i * 8, q, 32);
      for (uint32_t y = y0; y < y1; y++)
         for (uint32_t x = x0; x < x1; x++)
            if (z < rd[y * W + x])
               rd[y * W + x] = z, rc[y * W + x] = rgba;
   }
   VkDescriptorSet s = dset(&rects);
   VkCommandBuffer c = cmd(pool0);
   layout(c, col.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
   layout(c, dep.i, VK_IMAGE_ASPECT_DEPTH_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL);
   const float clear[4] = {0x10 / 255.0f, 0x20 / 255.0f, 0x30 / 255.0f, 0x40 / 255.0f};
   begin_render(c, &col, &dep, NULL, clear);
   vkCmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, p_rect);
   vkCmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, plg, 0, 1, &s, 0, NULL);
   float pc[4] = {(float)W, (float)H, 0, 0};
   vkCmdPushConstants(c, plg, VK_SHADER_STAGE_ALL, 0, 16, pc);
   vkCmdDraw(c, 6, N, 0, 0);
   vkCmdEndRendering(c);
   layout(c, col.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
          VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
   layout(c, dep.i, VK_IMAGE_ASPECT_DEPTH_BIT, VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
          VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
   copy_out(c, &col, VK_IMAGE_ASPECT_COLOR_BIT, &oc);
   copy_out(c, &dep, VK_IMAGE_ASPECT_DEPTH_BIT, &od);
   barrier(c);
   run_once(q0, c, timeout_ms);
   if (strcmp(cur->status, "run"))
      return;
   tamper(oc.p, W * H * 4ull);
   tamper(od.p, W * H * 4ull);
   compare_u32(oc.p, rc, W * H, "colour");
   compare_u32(od.p, (uint32_t *)rd, W * H, "depth");
   hash_add(oc.p, W * H * 4ull);
   hash_add(od.p, W * H * 4ull);
   extra(",\"rects\":%u,\"size\":\"%ux%u\"", N, W, H);
}

/* Millions of small triangles in layers with additive blending and depth: forces partial renders on a tiler.
 * Every pixel must count exactly `layers`, never show the occluded layer's green, and keep the last depth. */
static VkPipeline p_grid;
static void sc_partial_render(void)
{
   uint32_t W = size_level == 0 ? 128 : size_level == 1 ? 512 : 1024;
   uint32_t cells = size_level == 0 ? 32 : size_level == 1 ? 256 : 512;
   uint32_t layers = size_level == 0 ? 8 : size_level == 1 ? 32 : 64;
   struct img col = mkimg(VK_FORMAT_R8G8B8A8_UNORM, W, W, VK_SAMPLE_COUNT_1_BIT,
                          VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
                          VK_IMAGE_ASPECT_COLOR_BIT);
   struct img dep = mkimg(VK_FORMAT_D32_SFLOAT, W, W, VK_SAMPLE_COUNT_1_BIT,
                          VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
                          VK_IMAGE_ASPECT_DEPTH_BIT);
   struct buf oc = mkbuf(W * W * 4ull, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   struct buf od = mkbuf(W * W * 4ull, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   struct buf dummy = mkbuf(64, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
   VkDescriptorSet s = dset(&dummy);
   VkCommandBuffer c = cmd(pool0);
   layout(c, col.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
   layout(c, dep.i, VK_IMAGE_ASPECT_DEPTH_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL);
   const float clear[4] = {0, 0, 0, 0};
   begin_render(c, &col, &dep, NULL, clear);
   vkCmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, p_grid);
   vkCmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, plg, 0, 1, &s, 0, NULL);
   uint32_t pc[4] = {cells, layers, 1, 0};
   vkCmdPushConstants(c, plg, VK_SHADER_STAGE_ALL, 0, 16, pc);
   vkCmdDraw(c, cells * cells * 6, layers + 1, 0, 0);
   vkCmdEndRendering(c);
   layout(c, col.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
          VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
   layout(c, dep.i, VK_IMAGE_ASPECT_DEPTH_BIT, VK_IMAGE_LAYOUT_DEPTH_ATTACHMENT_OPTIMAL,
          VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
   copy_out(c, &col, VK_IMAGE_ASPECT_COLOR_BIT, &oc);
   copy_out(c, &dep, VK_IMAGE_ASPECT_DEPTH_BIT, &od);
   barrier(c);
   double t0 = now_ms();
   run_once(q0, c, timeout_ms * 4);
   if (strcmp(cur->status, "run"))
      return;
   double t1 = now_ms();
   tamper(oc.p, W * W * 4ull);
   tamper(od.p, W * W * 4ull);
   uint32_t want = layers, wrong = 0, green = 0, first = 0, dwrong = 0, dfirst = 0;
   const uint8_t *px = oc.p;
   const float *dz = od.p;
   float zl = 0.9f - (float)(layers - 1) * 0.001f;
   for (uint32_t i = 0; i < W * W; i++) {
      if ((px[4 * i] != want || px[4 * i + 2] || px[4 * i + 3]) && !wrong++)
         first = i;
      green += px[4 * i + 1] != 0;
      if (!(fabsf(dz[i] - zl) <= 2e-6f) && !dwrong++)
         dfirst = i;
   }
   check(!wrong, "partial_render: %u pixels with a wrong layer count, first at %u (r=%u, want %u)", wrong, first,
         px[4 * first], want);
   check(!green, "partial_render: the occluded layer shows on %u pixels (depth lost in a partial render)", green);
   check(!dwrong, "partial_render: %u depth values wrong, first at %u (%.7f, want %.7f)", dwrong, dfirst,
         dz[dfirst], zl);
   hash_add(oc.p, W * W * 4ull);
   extra(",\"size\":%u,\"triangles\":%llu,\"layers\":%u,\"gpu_wall_ms\":%.3f", W,
         2ull * cells * cells * (layers + 1), layers, t1 - t0);
}

/* 4x MSAA with a rendering-time resolve: covered pixels exact, partial coverage counted on a diagonal edge. */
static VkPipeline p_msaa;
static void sc_msaa(void)
{
   VkFormatProperties fp;
   vkGetPhysicalDeviceFormatProperties(pdev, VK_FORMAT_R8G8B8A8_UNORM, &fp);
   if (!(props.properties.limits.framebufferColorSampleCounts & VK_SAMPLE_COUNT_4_BIT)) {
      cur->status = "skip";
      return;
   }
   const uint32_t W = 64;
   struct img ms = mkimg(VK_FORMAT_R8G8B8A8_UNORM, W, W, VK_SAMPLE_COUNT_4_BIT, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT,
                         VK_IMAGE_ASPECT_COLOR_BIT);
   struct img rs = mkimg(VK_FORMAT_R8G8B8A8_UNORM, W, W, VK_SAMPLE_COUNT_1_BIT,
                         VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
                         VK_IMAGE_ASPECT_COLOR_BIT);
   struct buf o = mkbuf(W * W * 4ull, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   struct buf dummy = mkbuf(64, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
   VkDescriptorSet s = dset(&dummy);
   /* triangle with one axis-aligned corner region and a diagonal edge that avoids every sample position */
   float a[2] = {4.0f, 4.0f}, b[2] = {60.0f, 4.0f}, cc[2] = {4.0f, 57.3f};
   VkCommandBuffer c = cmd(pool0);
   layout(c, ms.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
   layout(c, rs.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
   const float clear[4] = {0, 0, 0, 0};
   begin_render(c, &ms, NULL, &rs, clear);
   vkCmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, p_msaa);
   vkCmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, plg, 0, 1, &s, 0, NULL);
   float pc[8] = {(float)W, (float)W, a[0], a[1], b[0], b[1], cc[0], cc[1]};
   vkCmdPushConstants(c, plg, VK_SHADER_STAGE_ALL, 0, 32, pc);
   vkCmdDraw(c, 3, 1, 0, 0);
   vkCmdEndRendering(c);
   layout(c, rs.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
          VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
   copy_out(c, &rs, VK_IMAGE_ASPECT_COLOR_BIT, &o);
   barrier(c);
   run_once(q0, c, timeout_ms);
   if (strcmp(cur->status, "run"))
      return;
   tamper(o.p, W * W * 4ull);
   static const float sp[4][2] = {{0.375f, 0.125f}, {0.875f, 0.375f}, {0.125f, 0.625f}, {0.625f, 0.875f}};
   int standard = props.properties.limits.standardSampleLocations;
   const uint8_t *px = o.p;
   uint32_t partial = 0, wrong = 0, first = 0, full = 0;
   for (uint32_t y = 0; y < W; y++)
      for (uint32_t x = 0; x < W; x++) {
         int k = 0;
         for (int i = 0; i < 4; i++) {
            float X = x + sp[i][0], Y = y + sp[i][1];
            /* inside: x >= 4, y >= 4, and on the inner side of the edge from b to cc */
            float e = (cc[0] - b[0]) * (Y - b[1]) - (cc[1] - b[1]) * (X - b[0]);
            k += X >= 4.0f && Y >= 4.0f && e > 0;
         }
         uint8_t v = px[4 * (y * W + x)];
         int want = (k * 255 + 2) / 4;
         int ok = standard ? abs((int)v - want) <= 1 : (k == 0 ? v == 0 : k == 4 ? v == 255 : 1);
         if (k == 4)
            full++;
         if (k && k < 4 && v && v < 255)
            partial++;
         if (!ok && !wrong++)
            first = y * W + x;
      }
   check(!wrong, "msaa: %u pixels with wrong coverage, first at %u (got %u)", wrong, first, px[4 * first]);
   check(partial > 20, "msaa: only %u partially covered pixels: multisampling did not happen", partial);
   hash_add(o.p, W * W * 4ull);
   extra(",\"partial_pixels\":%u,\"full_pixels\":%u,\"standard_locations\":%d", partial, full, standard);
}

/* Buffer fill and update, buffer to image, image to image, 2x nearest blit and image to buffer: exact. */
static void sc_copies(void)
{
   const uint32_t W = 64;
   struct buf src = mkbuf(W * W * 4ull, VK_BUFFER_USAGE_TRANSFER_SRC_BIT | VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   struct buf dst = mkbuf(W * W * 4ull * 5, VK_BUFFER_USAGE_TRANSFER_DST_BIT);   /* b (W*W) then big (4*W*W) */
   struct buf fb = mkbuf(4096, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
   uint32_t *s = src.p;
   for (uint32_t i = 0; i < W * W; i++)
      s[i] = mixu(i) | 0x01010101u;
   VkImageUsageFlags u = VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT;
   struct img a = mkimg(VK_FORMAT_R8G8B8A8_UNORM, W, W, VK_SAMPLE_COUNT_1_BIT, u, VK_IMAGE_ASPECT_COLOR_BIT);
   struct img b = mkimg(VK_FORMAT_R8G8B8A8_UNORM, W, W, VK_SAMPLE_COUNT_1_BIT, u, VK_IMAGE_ASPECT_COLOR_BIT);
   struct img big = mkimg(VK_FORMAT_R8G8B8A8_UNORM, 2 * W, 2 * W, VK_SAMPLE_COUNT_1_BIT, u,
                          VK_IMAGE_ASPECT_COLOR_BIT);
   VkCommandBuffer c = cmd(pool0);
   vkCmdFillBuffer(c, fb.b, 256, 2048, 0xDEADBEEFu);
   uint32_t upd[16];
   for (int i = 0; i < 16; i++)
      upd[i] = 0x1000u + i;
   vkCmdUpdateBuffer(c, fb.b, 3072, sizeof(upd), upd);
   layout(c, a.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
   layout(c, b.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
   layout(c, big.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
   VkBufferImageCopy bic = {.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .imageExtent = {W, W, 1}};
   vkCmdCopyBufferToImage(c, src.b, a.i, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bic);
   /* b gets a zero clear through a full copy first, then a sub-rectangle of a at an offset */
   vkCmdCopyBufferToImage(c, src.b, b.i, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bic);
   layout(c, a.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
          VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
   barrier(c);
   VkImageCopy ic = {.srcSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .srcOffset = {5, 7, 0},
                     .dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .dstOffset = {20, 11, 0},
                     .extent = {30, 25, 1}};
   vkCmdCopyImage(c, a.i, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, b.i, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &ic);
   VkImageBlit bl = {.srcSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .srcOffsets = {{0, 0, 0}, {W, W, 1}},
                     .dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1},
                     .dstOffsets = {{0, 0, 0}, {2 * W, 2 * W, 1}}};
   vkCmdBlitImage(c, a.i, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, big.i, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bl,
                  VK_FILTER_NEAREST);
   layout(c, b.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
          VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
   layout(c, big.i, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
          VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
   VkBufferImageCopy o1 = bic, o2 = {.bufferOffset = W * W * 4ull, .imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1},
                                     .imageExtent = {2 * W, 2 * W, 1}};
   vkCmdCopyImageToBuffer(c, b.i, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, dst.b, 1, &o1);
   vkCmdCopyImageToBuffer(c, big.i, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, dst.b, 1, &o2);
   barrier(c);
   run_once(q0, c, timeout_ms);
   if (strcmp(cur->status, "run"))
      return;
   uint32_t *d = dst.p, *f = fb.p;
   tamper(d, W * W * 4ull * 5);
   tamper(f, 4096);
   uint32_t *want = malloc(W * W * 4ull * 5), *wf = malloc(4096);
   memcpy(want, s, W * W * 4ull);
   for (uint32_t y = 0; y < 25; y++)
      for (uint32_t x = 0; x < 30; x++)
         want[(11 + y) * W + 20 + x] = s[(7 + y) * W + 5 + x];
   for (uint32_t y = 0; y < 2 * W; y++)
      for (uint32_t x = 0; x < 2 * W; x++)
         want[W * W + y * 2 * W + x] = s[(y / 2) * W + x / 2];
   memset(wf, SENTINEL, 4096);
   for (int i = 64; i < 64 + 512; i++)
      wf[i] = 0xDEADBEEFu;
   for (int i = 0; i < 16; i++)
      wf[768 + i] = 0x1000u + i;
   compare_u32(d, want, W * W, "image copy");
   compare_u32(d + W * W, want + W * W, 4 * W * W, "nearest blit 2x");
   compare_u32(f, wf, 1024, "fill and update");
   hash_add(d, W * W * 4ull * 5);
   hash_add(f, 4096);
}

/* A compute shader writes dispatch arguments; an indirect dispatch consumes them. */
static void sc_indirect(void)
{
   uint32_t n = 1u << 16;
   struct buf args = mkbuf(64, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT | VK_BUFFER_USAGE_INDIRECT_BUFFER_BIT);
   struct buf b = mkbuf(n * 4ull, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
   uint32_t *ref = malloc(n * 4ull);
   for (uint32_t i = 0; i < n; i++)
      ref[i] = ((uint32_t *)b.p)[i] = i * 7u;
   memset(args.p, 0, 64);   /* zero dispatch: a skipped argument write runs nothing and fails */
   VkDescriptorSet sa = dset(&args), sb = dset(&b);
   VkCommandBuffer c = cmd(pool0);
   vkCmdBindPipeline(c, VK_PIPELINE_BIND_POINT_COMPUTE, p_indirect);
   vkCmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_COMPUTE, plc, 0, 1, &sa, 0, NULL);
   uint32_t pc[2] = {0, n};
   vkCmdPushConstants(c, plc, VK_SHADER_STAGE_ALL, 0, 8, pc);
   vkCmdDispatch(c, 1, 1, 1);
   barrier(c);
   vkCmdBindPipeline(c, VK_PIPELINE_BIND_POINT_COMPUTE, p_chain);
   vkCmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_COMPUTE, plc, 0, 1, &sb, 0, NULL);
   uint32_t pc2[2] = {77, n};
   vkCmdPushConstants(c, plc, VK_SHADER_STAGE_ALL, 0, 8, pc2);
   vkCmdDispatchIndirect(c, args.b, 0);
   barrier(c);
   run_once(q0, c, timeout_ms);
   if (strcmp(cur->status, "run"))
      return;
   chain_ref(ref, n, 77);
   tamper(b.p, n * 4ull);
   compare_u32(b.p, ref, n, "indirect dispatch");
   hash_add(b.p, n * 4ull);
}

/* ------------------------------------------------------------------ setup and driver */
struct entry {
   const char *name;
   void (*fn)(void);
};
static const struct entry scenes[] = {
   {"compute_chain", sc_compute_chain}, {"burst", sc_burst}, {"cross_queue", sc_cross_queue},
   {"timestamps", sc_timestamps}, {"render_rects", sc_render_rects}, {"partial_render", sc_partial_render},
   {"msaa", sc_msaa}, {"copies", sc_copies}, {"indirect", sc_indirect},
};

static void setup(void)
{
   void *lib = dlopen("libvulkan.so.1", RTLD_NOW | RTLD_LOCAL);
   if (!lib)
      fail_setup("dlopen libvulkan.so.1", VK_ERROR_INITIALIZATION_FAILED);
   gipa = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vkGetInstanceProcAddr");
#define LG(n) n = (PFN_##n)gipa(NULL, #n);
   FNS_G(LG)
   VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "vkqual",
                            .apiVersion = VK_API_VERSION_1_3};
   VkInstanceCreateInfo ici = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app};
   VK(vkCreateInstance(&ici, NULL, &inst));
#define LI(n) n = (PFN_##n)gipa(inst, #n);
   FNS_I(LI)
   uint32_t n = 1;
   VkResult r = vkEnumeratePhysicalDevices(inst, &n, &pdev);
   if ((r != VK_SUCCESS && r != VK_INCOMPLETE) || !n)
      fail_setup("no Vulkan device", r);
   props.pNext = &props12;
   vkGetPhysicalDeviceProperties2(pdev, &props);
   vkGetPhysicalDeviceMemoryProperties(pdev, &memprops);
   VkPhysicalDeviceVulkan13Features f13 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
   VkPhysicalDeviceVulkan12Features f12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,
                                           .pNext = &f13};
   VkPhysicalDeviceFeatures2 f2 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2, .pNext = &f12};
   vkGetPhysicalDeviceFeatures2(pdev, &f2);
   if (!f12.timelineSemaphore || !f13.synchronization2 || !f13.dynamicRendering)
      fail_setup("needs timelineSemaphore, synchronization2 and dynamicRendering", VK_ERROR_FEATURE_NOT_PRESENT);
   VkQueueFamilyProperties qf[16];
   uint32_t nf = 16;
   vkGetPhysicalDeviceQueueFamilyProperties(pdev, &nf, qf);
   gfam = UINT32_MAX;
   for (uint32_t i = 0; i < nf; i++) {
      VkQueueFlags fl = qf[i].queueFlags;
      if ((fl & VK_QUEUE_GRAPHICS_BIT) && (fl & VK_QUEUE_COMPUTE_BIT) && gfam == UINT32_MAX)
         gfam = i;
      else if ((fl & VK_QUEUE_COMPUTE_BIT) && !(fl & VK_QUEUE_GRAPHICS_BIT) && cfam == UINT32_MAX)
         cfam = i;
   }
   if (gfam == UINT32_MAX)
      fail_setup("no graphics+compute queue", VK_ERROR_FEATURE_NOT_PRESENT);
   gcount = cfam == UINT32_MAX && qf[gfam].queueCount >= 2 ? 2 : 1;
   float prio[2] = {1, 1};
   VkDeviceQueueCreateInfo qci[2] = {
      {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = gfam, .queueCount = gcount,
       .pQueuePriorities = prio},
      {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = cfam, .queueCount = 1,
       .pQueuePriorities = prio}};
   VkPhysicalDeviceVulkan13Features e13 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES,
                                           .synchronization2 = VK_TRUE, .dynamicRendering = VK_TRUE};
   VkPhysicalDeviceVulkan12Features e12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,
                                           .pNext = &e13, .timelineSemaphore = VK_TRUE};
   VkDeviceCreateInfo dci = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext = &e12,
                             .queueCreateInfoCount = cfam == UINT32_MAX ? 1 : 2, .pQueueCreateInfos = qci};
   VK(vkCreateDevice(pdev, &dci, NULL, &dev));
   PFN_vkGetDeviceProcAddr gdpa = vkGetDeviceProcAddr;
#define LD(n) n = (PFN_##n)gdpa(dev, #n);
   FNS_D(LD)
   vkGetDeviceQueue(dev, gfam, 0, &q0);
   if (cfam != UINT32_MAX) {
      vkGetDeviceQueue(dev, cfam, 0, &q1);
      q1mode = "compute-family";
   } else if (gcount == 2) {
      vkGetDeviceQueue(dev, gfam, 1, &q1);
      q1mode = "second-queue";
   } else
      q1 = q0;
   VkCommandPoolCreateInfo pci = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .queueFamilyIndex = gfam};
   VK(vkCreateCommandPool(dev, &pci, NULL, &pool0));
   pci.queueFamilyIndex = cfam != UINT32_MAX ? cfam : gfam;
   VK(vkCreateCommandPool(dev, &pci, NULL, &pool1));
   VkDescriptorPoolSize ps = {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 64};
   VkDescriptorPoolCreateInfo dpi = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, .maxSets = 64,
                                     .poolSizeCount = 1, .pPoolSizes = &ps};
   VK(vkCreateDescriptorPool(dev, &dpi, NULL, &dpool));
   VkDescriptorSetLayoutBinding bnd = {0, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_ALL, NULL};
   VkDescriptorSetLayoutCreateInfo dli = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
                                          .bindingCount = 1, .pBindings = &bnd};
   VK(vkCreateDescriptorSetLayout(dev, &dli, NULL, &dsl));
   VkPushConstantRange pr = {VK_SHADER_STAGE_ALL, 0, 32};
   VkPipelineLayoutCreateInfo pli = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = 1,
                                     .pSetLayouts = &dsl, .pushConstantRangeCount = 1, .pPushConstantRanges = &pr};
   VK(vkCreatePipelineLayout(dev, &pli, NULL, &plc));
   VK(vkCreatePipelineLayout(dev, &pli, NULL, &plg));
   p_chain = compute(SHADER(spv_chain_comp));
   p_serial = compute(SHADER(spv_serial_comp));
   p_indirect = compute(SHADER(spv_indirect_comp));
   p_rect = graphics(SHADER(spv_rect_vert), SHADER(spv_rect_frag), VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_D32_SFLOAT,
                     VK_SAMPLE_COUNT_1_BIT, BLEND_NONE, 1);
   /* timestamps renders without depth: a separate pipeline would be needed for an attachment mismatch, so the
    * scene draws into colour only with a depth-less pipeline */
   p_grid = graphics(SHADER(spv_grid_vert), SHADER(spv_grid_frag), VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_D32_SFLOAT,
                     VK_SAMPLE_COUNT_1_BIT, BLEND_ADD, 1);
   p_msaa = graphics(SHADER(spv_tri_vert), SHADER(spv_white_frag), VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_UNDEFINED,
                     VK_SAMPLE_COUNT_4_BIT, BLEND_NONE, 0);
}

static VkPipeline p_rect_nodepth;

static void print_device(void)
{
   VkPhysicalDeviceProperties *p = &props.properties;
   printf("{\"device\":");
   jstr(stdout, p->deviceName);
   printf(",\"driver\":");
   jstr(stdout, props12.driverName);
   printf(",\"driver_info\":");
   jstr(stdout, props12.driverInfo);
   printf(",\"api\":\"%u.%u.%u\",\"driver_id\":%d,\"type\":%d,\"timestamp_period\":%.4f,\"second_queue\":\"%s\","
          "\"size\":%d,\"inject\":",
          VK_API_VERSION_MAJOR(p->apiVersion), VK_API_VERSION_MINOR(p->apiVersion),
          VK_API_VERSION_PATCH(p->apiVersion), props12.driverID, p->deviceType, p->limits.timestampPeriod, q1mode,
          size_level);
   jstr(stdout, inject);
   printf("}\n");
   fflush(stdout);
}

static int run_scene(const struct entry *e)
{
   struct scene s = {.name = e->name, .status = "run"};
   cur = &s;
   submit_count = 0;
   drop_at = !strcmp(e->name, "burst") ? 1500 : !strcmp(e->name, "cross_queue") ? 16
             : !strcmp(e->name, "compute_chain") ? 4 : !strcmp(e->name, "timestamps") ? 0 : 0;
   double t0 = now_ms();
   alarm(60);
   e->fn();
   alarm(0);
   if (!strcmp(s.status, "run"))
      s.status = s.bad ? "fail" : s.ok ? "pass" : "fail";
   printf("{\"scene\":");
   jstr(stdout, s.name);
   printf(",\"status\":\"%s\",\"ok\":%u,\"bad\":%u,\"first_bad\":", s.status, s.ok, s.bad);
   jstr(stdout, s.first_bad);
   if (s.have_hash)
      printf(",\"hash\":\"%016llx\"", (unsigned long long)s.hash);
   printf(",\"ms\":%.3f%s}\n", now_ms() - t0, s.extra);
   fflush(stdout);
   VK(vkDeviceWaitIdle(dev));
   VK(vkResetCommandPool(dev, pool0, 0));
   VK(vkResetCommandPool(dev, pool1, 0));
   return !strcmp(s.status, "pass") || !strcmp(s.status, "skip") ? 0 : 1;
}

int main(int argc, char **argv)
{
   const char *only = "all", *selftest = "";
   for (int i = 1; i < argc; i++) {
      if (!strcmp(argv[i], "--scene") && i + 1 < argc)
         only = argv[++i];
      else if (!strcmp(argv[i], "--size") && i + 1 < argc) {
         const char *v = argv[++i];
         size_level = !strcmp(v, "cpu") ? 0 : !strcmp(v, "full") ? 2 : 1;
      } else if (!strcmp(argv[i], "--inject") && i + 1 < argc)
         inject = argv[++i];
      else if (!strcmp(argv[i], "--timeout-ms") && i + 1 < argc)
         timeout_ms = atoi(argv[++i]);
      else if (!strcmp(argv[i], "--selftest") && i + 1 < argc)
         selftest = argv[++i];
      else if (!strcmp(argv[i], "--list")) {
         for (size_t k = 0; k < ARRAY_LEN(scenes); k++)
            puts(scenes[k].name);
         return 0;
      } else {
         fprintf(stderr, "usage: vkqual [--scene NAME|all] [--size cpu|smoke|full] [--inject flip|drop|nobarrier] "
                         "[--timeout-ms N] [--selftest crash|hang|silent] [--list]\n");
         return 2;
      }
   }
   if (*inject && strcmp(inject, "flip") && strcmp(inject, "drop") && strcmp(inject, "nobarrier")) {
      fprintf(stderr, "vkqual: unknown --inject %s\n", inject);
      return 2;
   }
   if (!strcmp(selftest, "silent"))
      return 0;   /* harness control: exit 0 with no output must not count as a pass */
   setup();
   (void)p_rect_nodepth;
   print_device();
   if (!strcmp(selftest, "crash"))
      raise(SIGSEGV);
   if (!strcmp(selftest, "hang"))
      for (;;)
         pause();
   int rc = 0, found = 0;
   for (size_t k = 0; k < ARRAY_LEN(scenes); k++)
      if (!strcmp(only, "all") || !strcmp(only, scenes[k].name)) {
         found = 1;
         rc |= run_scene(&scenes[k]);
      }
   if (!found) {
      fprintf(stderr, "vkqual: unknown scene %s\n", only);
      return 2;
   }
   /* Objects are released with the process; the device is idle after every scene (vkDeviceWaitIdle). */
   return rc;
}
