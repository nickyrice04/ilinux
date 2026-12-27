/* vkprobe: enumerate Vulkan devices and print one JSON document. No queues, no submissions.
 * Build: cc -O2 -I<mesa>/include -o vkprobe vkprobe.c -ldl   (loads libvulkan.so.1 at run time) */
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static PFN_vkGetInstanceProcAddr gipa;
#define LOAD(inst, name) PFN_##name name = (PFN_##name)gipa(inst, #name)

static void jstr(const char *k, const char *v, int comma) {
  printf("\"%s\":\"", k);
  for (const char *p = v; *p; p++) {
    if (*p == '"' || *p == '\\') putchar('\\');
    if ((unsigned char)*p >= 0x20) putchar(*p);
  }
  printf("\"%s", comma ? "," : "");
}

int main(void) {
  void *lib = dlopen("libvulkan.so.1", RTLD_NOW | RTLD_LOCAL);
  if (!lib) { fprintf(stderr, "no loader\n"); return 2; }
  gipa = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vkGetInstanceProcAddr");
  LOAD(NULL, vkCreateInstance);
  VkApplicationInfo app = {VK_STRUCTURE_TYPE_APPLICATION_INFO, NULL, "vkprobe", 1, "eyelinux", 1, VK_API_VERSION_1_4};
  VkInstanceCreateInfo ici = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, NULL, 0, &app, 0, NULL, 0, NULL};
  VkInstance inst;
  VkResult r = vkCreateInstance(&ici, NULL, &inst);
  if (r != VK_SUCCESS) { printf("{\"error\":\"vkCreateInstance %d\"}\n", r); return 3; }
  LOAD(inst, vkEnumeratePhysicalDevices);
  LOAD(inst, vkGetPhysicalDeviceProperties2);
  LOAD(inst, vkGetPhysicalDeviceFeatures2);
  LOAD(inst, vkEnumerateDeviceExtensionProperties);
  LOAD(inst, vkGetPhysicalDeviceMemoryProperties);
  LOAD(inst, vkDestroyInstance);
  uint32_t n = 0;
  vkEnumeratePhysicalDevices(inst, &n, NULL);
  VkPhysicalDevice *devs = calloc(n ? n : 1, sizeof *devs);
  vkEnumeratePhysicalDevices(inst, &n, devs);
  printf("{\"devices\":[");
  for (uint32_t i = 0; i < n; i++) {
    VkPhysicalDeviceDriverProperties drv = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES};
    VkPhysicalDeviceProperties2 p2 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, &drv};
    vkGetPhysicalDeviceProperties2(devs[i], &p2);
    VkPhysicalDeviceMeshShaderFeaturesEXT mesh = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MESH_SHADER_FEATURES_EXT};
    VkPhysicalDeviceRayQueryFeaturesKHR rq = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR, &mesh};
    VkPhysicalDeviceRayTracingPipelineFeaturesKHR rt = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_TRACING_PIPELINE_FEATURES_KHR, &rq};
    VkPhysicalDeviceGraphicsPipelineLibraryFeaturesEXT gpl = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_GRAPHICS_PIPELINE_LIBRARY_FEATURES_EXT, &rt};
    VkPhysicalDeviceDescriptorBufferFeaturesEXT db = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DESCRIPTOR_BUFFER_FEATURES_EXT, &gpl};
    VkPhysicalDeviceShaderObjectFeaturesEXT so = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_OBJECT_FEATURES_EXT, &db};
    VkPhysicalDeviceFragmentShaderBarycentricFeaturesKHR bary = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FRAGMENT_SHADER_BARYCENTRIC_FEATURES_KHR, &so};
    VkPhysicalDeviceExtendedDynamicState3FeaturesEXT eds3 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTENDED_DYNAMIC_STATE_3_FEATURES_EXT, &bary};
    VkPhysicalDeviceVulkan13Features v13 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES, &eds3};
    VkPhysicalDeviceVulkan12Features v12 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES, &v13};
    VkPhysicalDeviceVulkan11Features v11 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES, &v12};
    VkPhysicalDeviceFeatures2 f2 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2, &v11};
    vkGetPhysicalDeviceFeatures2(devs[i], &f2);
    uint32_t ne = 0;
    vkEnumerateDeviceExtensionProperties(devs[i], NULL, &ne, NULL);
    VkExtensionProperties *ext = calloc(ne ? ne : 1, sizeof *ext);
    vkEnumerateDeviceExtensionProperties(devs[i], NULL, &ne, ext);
    VkPhysicalDeviceMemoryProperties mp;
    vkGetPhysicalDeviceMemoryProperties(devs[i], &mp);
    unsigned long long heap = 0;
    for (uint32_t h = 0; h < mp.memoryHeapCount; h++) heap += mp.memoryHeaps[h].size;
    VkPhysicalDeviceProperties *p = &p2.properties;
    printf("%s{", i ? "," : "");
    jstr("name", p->deviceName, 1);
    jstr("driver_name", drv.driverName, 1);
    jstr("driver_info", drv.driverInfo, 1);
    printf("\"driver_id\":%u,\"api\":\"%u.%u.%u\",\"driver_version\":%u,\"vendor\":%u,\"device\":%u,\"type\":%u,",
           drv.driverID, VK_API_VERSION_MAJOR(p->apiVersion), VK_API_VERSION_MINOR(p->apiVersion),
           VK_API_VERSION_PATCH(p->apiVersion), p->driverVersion, p->vendorID, p->deviceID, p->deviceType);
    printf("\"conformance\":\"%u.%u.%u.%u\",", drv.conformanceVersion.major, drv.conformanceVersion.minor,
           drv.conformanceVersion.subminor, drv.conformanceVersion.patch);
    printf("\"heap_bytes\":%llu,\"max_image_2d\":%u,\"max_push\":%u,\"max_bound_sets\":%u,\"max_color_attachments\":%u,"
           "\"timestamp_period\":%f,\"subgroup\":%u,",
           heap, p->limits.maxImageDimension2D, p->limits.maxPushConstantsSize, p->limits.maxBoundDescriptorSets,
           p->limits.maxColorAttachments, p->limits.timestampPeriod, 0u);
    printf("\"features\":{\"geometryShader\":%u,\"tessellationShader\":%u,\"multiDrawIndirect\":%u,"
           "\"depthClamp\":%u,\"fillModeNonSolid\":%u,\"wideLines\":%u,\"sampleRateShading\":%u,\"dualSrcBlend\":%u,"
           "\"logicOp\":%u,\"textureCompressionBC\":%u,\"textureCompressionETC2\":%u,\"textureCompressionASTC_LDR\":%u,"
           "\"shaderFloat64\":%u,\"shaderInt64\":%u,\"shaderInt16\":%u,\"robustBufferAccess\":%u,\"pipelineStatisticsQuery\":%u,"
           "\"multiview\":%u,\"shaderDrawParameters\":%u,\"descriptorIndexing\":%u,\"bufferDeviceAddress\":%u,"
           "\"timelineSemaphore\":%u,\"shaderFloat16\":%u,\"dynamicRendering\":%u,\"synchronization2\":%u,"
           "\"maintenance4\":%u,\"eds3_count\":%u,\"fragmentShaderBarycentric\":%u,\"shaderObject\":%u,"
           "\"descriptorBuffer\":%u,\"graphicsPipelineLibrary\":%u,\"rayTracingPipeline\":%u,\"rayQuery\":%u,"
           "\"meshShader\":%u,\"taskShader\":%u},",
           f2.features.geometryShader, f2.features.tessellationShader, f2.features.multiDrawIndirect,
           f2.features.depthClamp, f2.features.fillModeNonSolid, f2.features.wideLines, f2.features.sampleRateShading,
           f2.features.dualSrcBlend, f2.features.logicOp, f2.features.textureCompressionBC,
           f2.features.textureCompressionETC2, f2.features.textureCompressionASTC_LDR, f2.features.shaderFloat64,
           f2.features.shaderInt64, f2.features.shaderInt16, f2.features.robustBufferAccess,
           f2.features.pipelineStatisticsQuery, v11.multiview, v11.shaderDrawParameters, v12.descriptorIndexing,
           v12.bufferDeviceAddress, v12.timelineSemaphore, v12.shaderFloat16, v13.dynamicRendering,
           v13.synchronization2, v13.maintenance4,
           eds3.extendedDynamicState3PolygonMode + eds3.extendedDynamicState3RasterizationSamples +
               eds3.extendedDynamicState3ColorBlendEnable + eds3.extendedDynamicState3ColorWriteMask +
               eds3.extendedDynamicState3DepthClampEnable,
           bary.fragmentShaderBarycentric, so.shaderObject, db.descriptorBuffer, gpl.graphicsPipelineLibrary,
           rt.rayTracingPipeline, rq.rayQuery, mesh.meshShader, mesh.taskShader);
    printf("\"extensions\":[");
    for (uint32_t e = 0; e < ne; e++) printf("%s\"%s\"", e ? "," : "", ext[e].extensionName);
    printf("]}");
    free(ext);
  }
  printf("]}\n");
  vkDestroyInstance(inst, NULL);
  return 0;
}
