// Offscreen Vulkan compute test for the two user page sizes on this J716c.
// Values are exact binary fractions. Check every output and both red zones.
#include <vulkan/vulkan.h>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdint>
#include <vector>
#include <stdexcept>
#include <cstdlib>
#include <fstream>
#include <string>
#include <unistd.h>
#include <sys/auxv.h>

static void check(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }
#define VK(expr) do { const auto ret=(expr); if(ret!=VK_SUCCESS) {std::fprintf(stderr,"VkResult %d\n",ret);check(false,#expr);} } while(0)
static constexpr int ROWS=512, K=256, TOKENS=32, GUARD=16;
struct Data {
    int8_t w[ROWS][K];
    _Float16 x[TOKENS][K];
    float out[GUARD+ROWS*TOKENS+GUARD];
};
static_assert(sizeof(Data)==213120);
int main(int argc, char** argv) try {
    check(argc==2,"needs expected page size");
    const unsigned long pages=getauxval(AT_PAGESZ);
    check(pages==std::stoul(argv[1]),"unexpected user page size");
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.pApplicationName="Eyelinux Q8 check";
    app.apiVersion=VK_API_VERSION_1_3;
    VkInstanceCreateInfo ii{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ii.pApplicationInfo=&app;
    VkInstance inst;
    VK(vkCreateInstance(&ii,nullptr,&inst));
    uint32_t n=0;
    VK(vkEnumeratePhysicalDevices(inst,&n,nullptr)); check(n==1,"GPU count");
    VkPhysicalDevice gpu;
    VK(vkEnumeratePhysicalDevices(inst,&n,&gpu));
    VkPhysicalDeviceProperties props{};
    vkGetPhysicalDeviceProperties(gpu,&props);
    check(strstr(props.deviceName,"Apple M5 Max") && props.deviceType==VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU,"GPU");
    vkGetPhysicalDeviceQueueFamilyProperties(gpu,&n,nullptr);
    std::vector<VkQueueFamilyProperties> qfam(n);
    vkGetPhysicalDeviceQueueFamilyProperties(gpu,&n,qfam.data());
    uint32_t fam=0;
    while(fam<n && !(qfam[fam].queueFlags&VK_QUEUE_COMPUTE_BIT)) ++fam;
    check(fam<n,"compute queue");
    float priority=1;
    VkDeviceQueueCreateInfo qi{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    qi.queueFamilyIndex=fam; qi.queueCount=1; qi.pQueuePriorities=&priority;
    VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    di.queueCreateInfoCount=1; di.pQueueCreateInfos=&qi;
    VkDevice dev; VK(vkCreateDevice(gpu,&di,nullptr,&dev));
    VkQueue queue; vkGetDeviceQueue(dev,fam,0,&queue);
    VkBufferCreateInfo bi{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bi.size=sizeof(Data); bi.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
    VkBuffer buf; VK(vkCreateBuffer(dev,&bi,nullptr,&buf));
    VkPhysicalDeviceMemoryProperties mp{};
    vkGetPhysicalDeviceMemoryProperties(gpu,&mp);
    VkMemoryRequirements mr{};
    vkGetBufferMemoryRequirements(dev,buf,&mr);
    VkMemoryAllocateInfo ma{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    ma.allocationSize=mr.size;
    constexpr unsigned req=VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    while(ma.memoryTypeIndex<mp.memoryTypeCount) {
        const unsigned i=ma.memoryTypeIndex;
        if ((mr.memoryTypeBits&(1u<<i)) && (mp.memoryTypes[i].propertyFlags&req)==req) break;
        ++ma.memoryTypeIndex;
    }
    check(ma.memoryTypeIndex<mp.memoryTypeCount,"coherent memory");
    VkDeviceMemory mem; VK(vkAllocateMemory(dev,&ma,nullptr,&mem));
    VK(vkBindBufferMemory(dev,buf,mem,0));
    void* ptr=nullptr; VK(vkMapMemory(dev,mem,0,sizeof(Data),0,&ptr));
    auto& data=*static_cast<Data*>(ptr);
    for(int i=0;i<ROWS;i++) for(int j=0;j<K;j++)
        data.w[i][j]=static_cast<int8_t>(((i*113+j*37+i*j*13+(i>>4)*5)%255)-127);
    for(int i=0;i<TOKENS;i++) for(int j=0;j<K;j++)
        data.x[i][j]=static_cast<_Float16>(((i*j*11+j*17+i*7)%63-31)/16.f);
    for(float& f:data.out) f=8765432.f;
    std::vector<float> ref;
    for(int t=0;t<TOKENS;++t) for(int r=0;r<ROWS;++r){
        float value=0;
        for(int k=0;k<K;++k) value+=data.w[r][k]*float(data.x[t][k]);
        ref.push_back(value);
    }
    VkDescriptorSetLayoutBinding binding{0,VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1,VK_SHADER_STAGE_COMPUTE_BIT,nullptr};
    VkDescriptorSetLayoutCreateInfo layoutInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    layoutInfo.bindingCount=1; layoutInfo.pBindings=&binding;
    VkDescriptorSetLayout layout;
    VK(vkCreateDescriptorSetLayout(dev,&layoutInfo,nullptr,&layout));
    VkPipelineLayoutCreateInfo plci{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    plci.setLayoutCount=1; plci.pSetLayouts=&layout;
    VkPipelineLayout pl; VK(vkCreatePipelineLayout(dev,&plci,nullptr,&pl));
    VkDescriptorPoolSize ps{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1};
    VkDescriptorPoolCreateInfo dpi{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    dpi.maxSets=1; dpi.poolSizeCount=1; dpi.pPoolSizes=&ps;
    VkDescriptorPool pool; VK(vkCreateDescriptorPool(dev,&dpi,nullptr,&pool));
    VkDescriptorSetAllocateInfo sai{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    sai.descriptorPool=pool; sai.descriptorSetCount=1; sai.pSetLayouts=&layout;
    VkDescriptorSet set; VK(vkAllocateDescriptorSets(dev,&sai,&set));
    VkDescriptorBufferInfo dbi{buf,0,sizeof(Data)};
    VkWriteDescriptorSet write{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
    write.dstSet=set; write.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
    write.descriptorCount=1; write.pBufferInfo=&dbi;
    vkUpdateDescriptorSets(dev,1,&write,0,nullptr);
    std::ifstream code("/probe/check.spv",std::ios::binary|std::ios::ate);
    const auto bytes=static_cast<long>(code.tellg());
    check(bytes>0 && bytes<1048576 && bytes%4==0,"shader length");
    std::vector<uint32_t> words(bytes/4);
    code.seekg(0); check(bool(code.read(reinterpret_cast<char*>(words.data()),bytes)),"shader read");
    VkShaderModuleCreateInfo sci{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    sci.codeSize=bytes; sci.pCode=words.data();
    VkShaderModule shader; VK(vkCreateShaderModule(dev,&sci,nullptr,&shader));
    VkComputePipelineCreateInfo pci{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
    pci.stage.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    pci.stage.stage=VK_SHADER_STAGE_COMPUTE_BIT; pci.stage.module=shader; pci.stage.pName="main"; pci.layout=pl;
    VkPipeline pipe; VK(vkCreateComputePipelines(dev,VK_NULL_HANDLE,1,&pci,nullptr,&pipe));
    VkCommandPoolCreateInfo poolInfo{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    poolInfo.queueFamilyIndex=fam;
    VkCommandPool cp; VK(vkCreateCommandPool(dev,&poolInfo,nullptr,&cp));
    VkCommandBufferAllocateInfo ci{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    ci.commandPool=cp; ci.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY; ci.commandBufferCount=1;
    VkCommandBuffer cb; VK(vkAllocateCommandBuffers(dev,&ci,&cb));
    VkCommandBufferBeginInfo start{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    VK(vkBeginCommandBuffer(cb,&start));
    vkCmdBindPipeline(cb,VK_PIPELINE_BIND_POINT_COMPUTE,pipe);
    vkCmdBindDescriptorSets(cb,VK_PIPELINE_BIND_POINT_COMPUTE,pl,0,1,&set,0,nullptr);
    vkCmdDispatch(cb,ROWS,TOKENS,1);
    VkMemoryBarrier barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
    barrier.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT; barrier.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&barrier,0,nullptr,0,nullptr);
    VK(vkEndCommandBuffer(cb));
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO}; submit.commandBufferCount=1; submit.pCommandBuffers=&cb;
    VkFenceCreateInfo fi{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VkFence fence; VK(vkCreateFence(dev,&fi,nullptr,&fence));
    VK(vkQueueSubmit(queue,1,&submit,fence)); VK(vkWaitForFences(dev,1,&fence,VK_TRUE,4000000000ull));
    for(int i=0;i<GUARD;i++) check(data.out[i]==8765432.f && data.out[GUARD+ref.size()+i]==8765432.f,"out of bounds");
    for(size_t i=0;i<ref.size();++i) check(data.out[GUARD+i]==ref[i],"matrix mismatch");
    std::ifstream maps("/proc/self/maps");
    std::string line,icd;
    while(std::getline(maps,line)) if(line.find("libvulkan_asahi.so")!=std::string::npos) {
        auto path=line.substr(line.find('/'));
        check(icd.empty()||path==icd,"mixed providers");
        icd=path;
    }
    check(!icd.empty(),"missing provider");
    vkDestroyFence(dev,fence,nullptr); vkDestroyCommandPool(dev,cp,nullptr);
    vkDestroyPipeline(dev,pipe,nullptr); vkDestroyShaderModule(dev,shader,nullptr);
    vkDestroyDescriptorPool(dev,pool,nullptr); vkDestroyPipelineLayout(dev,pl,nullptr);
    vkDestroyDescriptorSetLayout(dev,layout,nullptr);
    vkUnmapMemory(dev,mem); vkDestroyBuffer(dev,buf,nullptr); vkFreeMemory(dev,mem,nullptr);
    vkDestroyDevice(dev,nullptr); vkDestroyInstance(inst,nullptr);
    std::printf("MATCH %zu pages %lu ICD %s\n",ref.size(),pages,icd.c_str());
    return 0;
} catch (const std::exception& e){std::fprintf(stderr,"probe failed: %s\n",e.what());return 1;}
