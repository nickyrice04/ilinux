/* One fixed, isolated, exact Vulkan dispatch. No filenames or device selectors from argv. */
#define _GNU_SOURCE
#include <link.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <vulkan/vulkan_core.h>
#include "packed.h"
#include "reference.h"

#define REQUIRE(x) do { if (!(x)) { fprintf(stderr, "guard:%d\n", __LINE__); _exit(3); } } while (0)
#define VK(x) REQUIRE((x) == VK_SUCCESS)
#define D14 "/home/omarchy/.local/share/eyelinux/parity-vulkan-53d0ae50e04"
static const char *expected_driver;
static int driver_count;

static int library(struct dl_phdr_info *info, size_t size, void *data)
{
    (void)size;
    (void)data;
    if (strstr(info->dlpi_name, "/libvulkan_") || !strcmp(info->dlpi_name, "/lab/lvp.so")) {
        REQUIRE(!strcmp(info->dlpi_name, expected_driver));
        ++driver_count;
    }
    return 0;
}

static unsigned check(uint32_t *data, const uint32_t *ref, int cpu, int fault)
{
    uint64_t h = UINT64_C(0xcbf29ce484222325);
    unsigned bad = 0;
    if (fault == 1)
        data[(QS_ROWS/2)*QS_STRIDE+170] ^= 0x5a;
    for (unsigned t=0; t<QS_ROWS; ++t) {
        unsigned w = (t*13u + 5u) % QS_ROWS;
        const uint32_t *r = ref+t*QS_STRIDE;
        uint32_t *x = data+t*QS_STRIDE;
        bad += !!memcmp(data+w*QS_STRIDE, r, 104*4);
        bad += !!memcmp(x+104, r+104, 64*4);
        bad += !!memcmp(x+168, r+168, 4*4);
        bad += !!memcmp(x+172, r+172, 4*4);
        for (unsigned j=0; j<16; ++j)
            h = (h ^ ((unsigned char *)(x+168))[j]) * UINT64_C(0x100000001b3);
    }
    printf("{\"engine\":\"%s\",\"scene\":\"qwen_packed\",\"experts\":37,\"width\":256,"
           "\"dot_products\":111,\"ok\":%u,\"bad\":%u,\"hash\":\"%016llx\"}\n",
           cpu ? "lavapipe" : "d14", 148-bad, bad, (unsigned long long)h);
    return bad;
}

int main(int argc, char **argv)
{
    alarm(8);
    char exe[256] = {0};
    const char *icd = getenv("VK_DRIVER_FILES");
    REQUIRE(icd && getuid() == 1000 && geteuid() == 1000 &&
            readlink("/proc/self/exe", exe, sizeof(exe)-1) > 0 && !strcmp(exe, "/lab/check"));
    int cpu = !strcmp(icd, "/lab/lvp.json");
    REQUIRE(cpu ? (access("/dev/dri", F_OK) && access("/sys/class/drm", F_OK))
                : (!strcmp(icd, D14 "/asahi.json") && argc == 1));
    expected_driver = cpu ? "/lab/lvp.so" : D14 "/libvulkan_asahi.so";
    int fault = argc == 1 ? 0 : argc == 2 && !strcmp(argv[1], "flip") ? 1 :
                argc == 2 && !strcmp(argv[1], "drop") ? 2 : -1;
    REQUIRE(fault >= 0);
    VkApplicationInfo ai = {.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion=VK_API_VERSION_1_3};
    VkInstanceCreateInfo ci = {.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo=&ai};
    VkInstance instance;
    VK(vkCreateInstance(&ci, NULL, &instance));
    uint32_t count = 1;
    VkPhysicalDevice gpu;
    VK(vkEnumeratePhysicalDevices(instance, &count, &gpu));
    REQUIRE(count == 1);
    VkPhysicalDeviceDriverProperties driver = {.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES};
    VkPhysicalDeviceProperties2 props = {.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, .pNext=&driver};
    vkGetPhysicalDeviceProperties2(gpu, &props);
    dl_iterate_phdr(library, NULL);
    REQUIRE(driver_count == 1);
    if (cpu) {
        REQUIRE(props.properties.deviceType == VK_PHYSICAL_DEVICE_TYPE_CPU &&
                strstr(props.properties.deviceName, "llvmpipe"));
    } else {
        REQUIRE(props.properties.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU &&
                !strcmp(props.properties.deviceName, "Apple M5 Max (G17C B1)") &&
                !strcmp(driver.driverName, "Borealis") &&
                !strcmp(driver.driverInfo, "Mesa 27.0.0-devel (git-53d0ae50e0), Borealis, derived from Honeykrisp"));
    }
    VkQueueFamilyProperties families[16];
    count = 16;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &count, families);
    uint32_t family = 0;
    while (family < count && !(families[family].queueFlags & VK_QUEUE_COMPUTE_BIT))
        ++family;
    REQUIRE(family < count);
    float priority = 1;
    VkDeviceQueueCreateInfo qc = {.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex=family,
                                  .queueCount=1, .pQueuePriorities=&priority};
    VkPhysicalDeviceVulkan13Features features = {.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES,
                                                 .maintenance4=VK_TRUE};
    VkDeviceCreateInfo dc = {.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext=&features,
                             .pQueueCreateInfos=&qc, .queueCreateInfoCount=1};
    VkDevice dev;
    VK(vkCreateDevice(gpu, &dc, NULL, &dev));
    VkQueue queue;
    vkGetDeviceQueue(dev, family, 0, &queue);

    VkBufferCreateInfo bc = {.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size=QS_WORDS*4,
                             .usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT};
    VkBuffer buffer;
    VK(vkCreateBuffer(dev, &bc, NULL, &buffer));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(dev, buffer, &req);
    VkPhysicalDeviceMemoryProperties mem;
    vkGetPhysicalDeviceMemoryProperties(gpu, &mem);
    unsigned index = 0;
    VkMemoryPropertyFlags flags = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    while (index < mem.memoryTypeCount && (!(req.memoryTypeBits & (1u << index)) ||
           (mem.memoryTypes[index].propertyFlags & flags) != flags))
        ++index;
    REQUIRE(index < mem.memoryTypeCount);
    VkMemoryAllocateInfo alloc = {.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize=req.size,
                                  .memoryTypeIndex=index};
    VkDeviceMemory memory;
    VK(vkAllocateMemory(dev, &alloc, NULL, &memory));
    VK(vkBindBufferMemory(dev, buffer, memory, 0));
    void *mapped;
    VK(vkMapMemory(dev, memory, 0, VK_WHOLE_SIZE, 0, &mapped));
    uint32_t expected[QS_WORDS], *data = mapped;
    memset(expected, 0xa5, sizeof(expected));
    memset(data, 0xa5, sizeof(expected));
    for (unsigned t=0; t<QS_ROWS; ++t) {
        uint32_t *r = expected + QS_STRIDE*t;
        qs_make(r, t);
        unsigned w = (t*13u + 5u) % QS_ROWS;
        memcpy(data+w*QS_STRIDE, r, 104*4);
        memcpy(data+t*QS_STRIDE+104, r+104, 64*4);
    }
    VkDescriptorSetLayoutBinding binding = {0, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL};
    VkDescriptorSetLayoutCreateInfo li = {.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
                                          .bindingCount=1, .pBindings=&binding};
    VkDescriptorSetLayout layout;
    VK(vkCreateDescriptorSetLayout(dev, &li, NULL, &layout));
    VkDescriptorPoolSize poolsize = {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1};
    VkDescriptorPoolCreateInfo pi = {.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
                                     .maxSets=1, .poolSizeCount=1, .pPoolSizes=&poolsize};
    VkDescriptorPool pool;
    VK(vkCreateDescriptorPool(dev, &pi, NULL, &pool));
    VkDescriptorSetAllocateInfo si = {.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
                                       .descriptorPool=pool, .descriptorSetCount=1, .pSetLayouts=&layout};
    VkDescriptorSet set;
    VK(vkAllocateDescriptorSets(dev, &si, &set));
    VkDescriptorBufferInfo db = {buffer, 0, QS_WORDS*4};
    VkWriteDescriptorSet wr = {.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet=set, .descriptorCount=1,
                               .descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo=&db};
    vkUpdateDescriptorSets(dev, 1, &wr, 0, NULL);
    VkPipelineLayoutCreateInfo pl = {.sType=VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
                                      .setLayoutCount=1, .pSetLayouts=&layout};
    VkPipelineLayout pipeline_layout;
    VK(vkCreatePipelineLayout(dev, &pl, NULL, &pipeline_layout));
    VkShaderModuleCreateInfo sm = {.sType=VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
                                   .codeSize=sizeof(spirv), .pCode=spirv};
    VkShaderModule shader;
    VK(vkCreateShaderModule(dev, &sm, NULL, &shader));
    VkComputePipelineCreateInfo cp = {.sType=VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO, .layout=pipeline_layout,
        .stage={.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
                .stage=VK_SHADER_STAGE_COMPUTE_BIT, .module=shader, .pName="main"}};
    VkPipeline pipeline;
    VK(vkCreateComputePipelines(dev, VK_NULL_HANDLE, 1, &cp, NULL, &pipeline));

    VkCommandPoolCreateInfo cmdinfo = {.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .queueFamilyIndex=family};
    VkCommandPool cmdpool;
    VK(vkCreateCommandPool(dev, &cmdinfo, NULL, &cmdpool));
    VkCommandBufferAllocateInfo cbinfo = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
                                           .commandPool=cmdpool, .commandBufferCount=1};
    VkCommandBuffer cmd;
    VK(vkAllocateCommandBuffers(dev, &cbinfo, &cmd));
    VkCommandBufferBeginInfo begin = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    VK(vkBeginCommandBuffer(cmd, &begin));
    if (fault != 2) {
        vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
        vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline_layout, 0, 1, &set, 0, NULL);
        vkCmdDispatch(cmd, QS_ROWS, 1, 1);
        VkMemoryBarrier barrier = {.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER, .srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,
                                   .dstAccessMask=VK_ACCESS_HOST_READ_BIT};
        vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_HOST_BIT,
                             0, 1, &barrier, 0, NULL, 0, NULL);
    }
    VK(vkEndCommandBuffer(cmd));
    VkSubmitInfo submit = {.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount=1, .pCommandBuffers=&cmd};
    VkFenceCreateInfo fi = {.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VkFence fence;
    VK(vkCreateFence(dev, &fi, NULL, &fence));
    VK(vkQueueSubmit(queue, 1, &submit, fence));
    VK(vkWaitForFences(dev, 1, &fence, VK_TRUE, 2000000000ull));
    unsigned bad = check(data, expected, cpu, fault);
    vkDestroyFence(dev, fence, NULL);
    vkDestroyCommandPool(dev, cmdpool, NULL);
    vkDestroyPipeline(dev, pipeline, NULL);
    vkDestroyShaderModule(dev, shader, NULL);
    vkDestroyPipelineLayout(dev, pipeline_layout, NULL);
    vkDestroyDescriptorPool(dev, pool, NULL);
    vkDestroyDescriptorSetLayout(dev, layout, NULL);
    vkUnmapMemory(dev, memory);
    vkDestroyBuffer(dev, buffer, NULL);
    vkFreeMemory(dev, memory, NULL);
    vkDestroyDevice(dev, NULL);
    vkDestroyInstance(instance, NULL);
    return bad ? 1 : 0;
}
