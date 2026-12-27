// Vulkan 1.3 offscreen 3D material stress test for G17C.
// One process per cold/warm condition, independent pipeline, draw and transfer clocks.
#include <vulkan/vulkan.h>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <array>
#include <algorithm>
#include <stdexcept>
#include <cstdio>
#include <chrono>
#include <iostream>
#include <fstream>
#include <vector>
#include <cmath>
#include <string>
#include <unistd.h>
#include <sys/resource.h>
#include <sys/stat.h>
using namespace std;
static void need(bool v,const char* what){if(!v)throw runtime_error(what);}
static void need(bool v,string what){if(!v)throw runtime_error(what);}
#define VK(expr) do{ VkResult vr=(expr); if(vr!=VK_SUCCESS)throw runtime_error(string(#expr)+" result "+to_string(vr)); }while(0)
static double us(){return chrono::duration<double,micro>(chrono::steady_clock::now().time_since_epoch()).count();}
static constexpr uint32_t W=896,H=504,T=128;
static constexpr VkFormat RGBA=VK_FORMAT_R8G8B8A8_UNORM, Z=VK_FORMAT_D32_SFLOAT;
static constexpr auto COLOR=VK_IMAGE_ASPECT_COLOR_BIT;
static constexpr auto DEPTH=VK_IMAGE_ASPECT_DEPTH_BIT;
static constexpr double PI=3.141592653589793;
static const char* DIR="/opt/material/";
static vector<uint32_t> words(const string& file,size_t maxbytes=4u<<20){
    ifstream f(file,ios::binary|ios::ate);
    auto n=f.tellg();
    need(n>=20 && size_t(n)<=maxbytes && n%4==0,"SPIR-V size");
    vector<uint32_t>b(n/4);
    f.seekg(0);f.read((char*)b.data(),n);
    need(f.good() && b[0]==0x07230203,"SPIR-V");return b;
}
struct V{float x,y,z,nx,ny,nz,u,v;};
struct Buf{VkBuffer b{};VkDeviceMemory mem{};void* p{};};
struct Image{VkImage b{};VkDeviceMemory mem{};VkImageView view{};};
struct Stamp{double record=0,submit=0,gpu=-1,frame=0;uint64_t hash=0;uint32_t filled=0;};
struct Feedback {
    VkPipelineCreationFeedback pipeline{};
    array<VkPipelineCreationFeedback,2> parts{};
    VkPipelineCreationFeedbackCreateInfo info{VK_STRUCTURE_TYPE_PIPELINE_CREATION_FEEDBACK_CREATE_INFO,nullptr,&pipeline,2,parts.data()};
    void print(){
        for(auto f:{pipeline,parts[0],parts[1]}){
            bool ok=f.flags&VK_PIPELINE_CREATION_FEEDBACK_VALID_BIT;
            need(ok||f.flags==0,"bad feedback");
            cout<<' '<<f.flags<<' '<<(ok?double(f.duration)/1000.:-1.);
        }
    }
};
struct Studio{
    VkInstance inst{};
    VkPhysicalDevice pd{};
    VkPhysicalDeviceProperties props{};
    VkPhysicalDeviceMemoryProperties memory{};
    VkDevice d{};VkQueue q{};uint32_t family=UINT32_MAX,bits=0;
    VkCommandPool pool{};VkCommandBuffer cmd{};VkFence fence{};
    VkQueryPool timer{};VkDescriptorSetLayout sl{};VkDescriptorPool sp{};
    VkDescriptorSet ds{};VkPipelineLayout pl{};VkPipelineCache pc{};
    VkShaderModule vs{},fs{};
    VkSampler sampler{};
    Image target,depth,pattern;
    Buf verts,inds,pixels,stage;
    uint32_t count{};
    bool canProbe=false;
    uint32_t index(uint32_t mask,VkMemoryPropertyFlags flags){
        for(uint32_t i=0;i<memory.memoryTypeCount;i++)
            if((mask&(1u<<i)) && (memory.memoryTypes[i].propertyFlags&flags)==flags)return i;
        throw runtime_error("memory type");
    }
    VkDeviceMemory alloc(VkMemoryRequirements req,VkMemoryPropertyFlags flags){
        VkDeviceMemory m;
        VkMemoryAllocateInfo a{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,nullptr,req.size,index(req.memoryTypeBits,flags)};
        VK(vkAllocateMemory(d,&a,nullptr,&m));return m;
    }
    void buffer(Buf& b,size_t n,VkBufferUsageFlags usage,const void* src=nullptr){
        VkBufferCreateInfo a{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        a.size=n;a.usage=usage;
        VK(vkCreateBuffer(d,&a,nullptr,&b.b));
        VkMemoryRequirements req;vkGetBufferMemoryRequirements(d,b.b,&req);
        b.mem=alloc(req,VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        VK(vkBindBufferMemory(d,b.b,b.mem,0));
        VK(vkMapMemory(d,b.mem,0,n,0,&b.p));if(src)memcpy(b.p,src,n);
    }
    void makeImage(Image& x,uint32_t w,uint32_t h,VkFormat fmt,VkImageUsageFlags flags,VkImageAspectFlags aspect){
        VkImageCreateInfo a{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
        a.imageType=VK_IMAGE_TYPE_2D;a.format=fmt;a.extent={w,h,1};a.mipLevels=1;a.arrayLayers=1;
        a.samples=VK_SAMPLE_COUNT_1_BIT;a.tiling=VK_IMAGE_TILING_OPTIMAL;a.usage=flags;
        VK(vkCreateImage(d,&a,nullptr,&x.b));
        VkMemoryRequirements req;vkGetImageMemoryRequirements(d,x.b,&req);
        x.mem=alloc(req,VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        VK(vkBindImageMemory(d,x.b,x.mem,0));
        VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
        vi.image=x.b;vi.viewType=VK_IMAGE_VIEW_TYPE_2D;vi.format=fmt;
        vi.subresourceRange={aspect,0,1,0,1};
        VK(vkCreateImageView(d,&vi,nullptr,&x.view));
    }
    void barrier(Image& im,VkImageAspectFlags aspect,VkImageLayout from,VkImageLayout to,
        VkPipelineStageFlags old,VkAccessFlags src,VkPipelineStageFlags next,VkAccessFlags dst){
        VkImageMemoryBarrier b{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        b.oldLayout=from;b.newLayout=to;b.image=im.b;b.srcAccessMask=src;b.dstAccessMask=dst;
        b.srcQueueFamilyIndex=b.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED;
        b.subresourceRange={aspect,0,1,0,1};
        vkCmdPipelineBarrier(cmd,old,next,0,0,nullptr,0,nullptr,1,&b);
    }
    void begin(){
        VK(vkResetCommandPool(d,pool,0));
        VkCommandBufferBeginInfo b{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        b.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        VK(vkBeginCommandBuffer(cmd,&b));
    }
    void go(){
        VK(vkEndCommandBuffer(cmd));
        VkSubmitInfo s{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        s.commandBufferCount=1;s.pCommandBuffers=&cmd;
        VK(vkResetFences(d,1,&fence));VK(vkQueueSubmit(q,1,&s,fence));
        VK(vkWaitForFences(d,1,&fence,VK_TRUE,5000000000ull));
    }
    void init(){
        VkApplicationInfo a{VK_STRUCTURE_TYPE_APPLICATION_INFO};
        a.pApplicationName="EyelinuxMaterials";a.apiVersion=VK_API_VERSION_1_3;
        VkInstanceCreateInfo i{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};i.pApplicationInfo=&a;
        VK(vkCreateInstance(&i,nullptr,&inst));
        uint32_t n=0;
        VK(vkEnumeratePhysicalDevices(inst,&n,nullptr));need(n==1,"expected only the Apple GPU");
        VK(vkEnumeratePhysicalDevices(inst,&n,&pd));vkGetPhysicalDeviceProperties(pd,&props);
        need(props.apiVersion>=VK_API_VERSION_1_3 && strstr(props.deviceName,"Apple M5 Max"),"unsupported device");
        vkGetPhysicalDeviceMemoryProperties(pd,&memory);
        VkPhysicalDeviceVulkan13Features want{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
        VkPhysicalDeviceFeatures2 query{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,&want};
        vkGetPhysicalDeviceFeatures2(pd,&query);need(want.dynamicRendering,"dynamic rendering");
        canProbe=want.pipelineCreationCacheControl;
        vkGetPhysicalDeviceQueueFamilyProperties(pd,&n,nullptr);vector<VkQueueFamilyProperties> qp(n);
        vkGetPhysicalDeviceQueueFamilyProperties(pd,&n,qp.data());
        for(uint32_t k=0;k<n;k++)if(qp[k].queueFlags&VK_QUEUE_GRAPHICS_BIT){
            family=k;bits=qp[k].timestampValidBits;break;
        }
        need(family<n,"graphics queue");
        float priority=1.f;
        VkDeviceQueueCreateInfo qc{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,nullptr,0,family,1,&priority};
        VkPhysicalDeviceVulkan13Features use{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
        use.dynamicRendering=VK_TRUE;use.pipelineCreationCacheControl=canProbe;
        VkDeviceCreateInfo ci{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,&use};
        ci.queueCreateInfoCount=1;ci.pQueueCreateInfos=&qc;
        VK(vkCreateDevice(pd,&ci,nullptr,&d));vkGetDeviceQueue(d,family,0,&q);
        VkCommandPoolCreateInfo cpi{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,nullptr,0,family};
        VK(vkCreateCommandPool(d,&cpi,nullptr,&pool));
        VkCommandBufferAllocateInfo ai{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,nullptr,pool,VK_COMMAND_BUFFER_LEVEL_PRIMARY,1};
        VK(vkAllocateCommandBuffers(d,&ai,&cmd));VkFenceCreateInfo fci{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        VK(vkCreateFence(d,&fci,nullptr,&fence));
        if(bits){
            VkQueryPoolCreateInfo qi{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
            qi.queryType=VK_QUERY_TYPE_TIMESTAMP;qi.queryCount=2;
            VK(vkCreateQueryPool(d,&qi,nullptr,&timer));
        }
        cout<<"device "<<props.vendorID<<' '<<props.deviceID<<' '<<props.driverVersion<<' '<<props.apiVersion<<' '<<bits<<' '<<canProbe<<' '<<props.deviceName<<endl;
    }
    void mesh(){
        // Analytic torus with smooth normals and per-vertex texture seams.
        constexpr unsigned S=96,K=48;
        vector<V> v;vector<uint16_t> ix;
        for(unsigned i=0;i<=S;i++)for(unsigned j=0;j<=K;j++){
            float u=float(i)/S,w=float(j)/K;
            double a=2*PI*u,b=2*PI*w;
            float c=cos(a),s=sin(a),x=cos(b),y=sin(b);
            float radius=.637f+.349f*x;
            v.push_back({radius*c,radius*s,.349f*y,x*c,x*s,y,2*u,w});
            if(i==S||j==K)continue;
            uint16_t h=uint16_t(i*(K+1)+j),k=h+K+1;
            ix.insert(ix.end(),{h,k,uint16_t(h+1),k,uint16_t(k+1),uint16_t(h+1)});
        }
        count=ix.size();
        buffer(verts,v.size()*sizeof(V),VK_BUFFER_USAGE_VERTEX_BUFFER_BIT,v.data());
        buffer(inds,ix.size()*sizeof(uint16_t),VK_BUFFER_USAGE_INDEX_BUFFER_BIT,ix.data());
        buffer(pixels,W*H*8,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
        vector<uint8_t> tex(T*T*4);
        for(uint32_t i=0;i<T;i++)for(uint32_t j=0;j<T;j++){
            auto p=&tex[(i*T+j)*4];
            double x=2*PI*i/T,y=2*PI*j/T;
            p[0]=uint8_t(137+54*cos(5*x+4*y)+43*sin(15*y-9*x));
            p[1]=uint8_t(128+84*cos(3*y-3*x));p[2]=uint8_t(130+122*sin(3*x)*cos(5*y));p[3]=255;
        }
        buffer(stage,tex.size(),VK_BUFFER_USAGE_TRANSFER_SRC_BIT,tex.data());
        makeImage(pattern,T,T,RGBA,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT,COLOR);
        makeImage(target,W,H,RGBA,VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT,COLOR);
        makeImage(depth,W,H,Z,VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT,DEPTH);
        begin();
        barrier(pattern,COLOR,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,0,
                VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_WRITE_BIT);
        VkBufferImageCopy copy{};copy.imageSubresource={COLOR,0,0,1};copy.imageExtent={T,T,1};
        vkCmdCopyBufferToImage(cmd,stage.b,pattern.b,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,1,&copy);
        barrier(pattern,COLOR,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_WRITE_BIT,VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,VK_ACCESS_SHADER_READ_BIT);
        go();
    }
    void layout(){
        VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
        si.magFilter=si.minFilter=VK_FILTER_LINEAR;
        VK(vkCreateSampler(d,&si,nullptr,&sampler));
        VkDescriptorSetLayoutBinding tex{0,VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,1,VK_SHADER_STAGE_FRAGMENT_BIT,nullptr};
        VkDescriptorSetLayoutCreateInfo li{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,nullptr,0,1,&tex};
        VK(vkCreateDescriptorSetLayout(d,&li,nullptr,&sl));
        VkDescriptorPoolSize sz{tex.descriptorType,1};
        VkDescriptorPoolCreateInfo pi{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,nullptr,0,1,1,&sz};
        VK(vkCreateDescriptorPool(d,&pi,nullptr,&sp));
        VkDescriptorSetAllocateInfo a{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,nullptr,sp,1,&sl};
        VK(vkAllocateDescriptorSets(d,&a,&ds));
        VkDescriptorImageInfo di{sampler,pattern.view,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
        VkWriteDescriptorSet wr{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
        wr.dstSet=ds;wr.descriptorCount=1;wr.descriptorType=tex.descriptorType;wr.pImageInfo=&di;
        vkUpdateDescriptorSets(d,1,&wr,0,nullptr);
        VkPipelineLayoutCreateInfo plci{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,nullptr,0,1,&sl};
        VK(vkCreatePipelineLayout(d,&plci,nullptr,&pl));
        auto shader=[&](const char* f,VkShaderModule& m){
            auto code=words(string(DIR)+f);
            VkShaderModuleCreateInfo sc{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,nullptr,0,code.size()*4,code.data()};
            VK(vkCreateShaderModule(d,&sc,nullptr,&m));
        };
        shader("studio.vert.spv",vs);shader("studio.frag.spv",fs);
    }
    bool header(const vector<uint8_t>& data){
        VkPipelineCacheHeaderVersionOne h{};
        if(data.size()<sizeof(h))return false;
        memcpy(&h,data.data(),sizeof(h));
        return h.headerSize==sizeof(h) && h.headerVersion==VK_PIPELINE_CACHE_HEADER_VERSION_ONE &&
               h.vendorID==props.vendorID && h.deviceID==props.deviceID &&
               !memcmp(props.pipelineCacheUUID,h.pipelineCacheUUID,VK_UUID_SIZE);
    }
    void makeCache(const string& mode){
        if(mode=="none")return;
        vector<uint8_t> b;
        if(mode=="use"){
            ifstream f("input.bin",ios::binary|ios::ate);
            auto n=f.tellg();need(n>=32 && n<=(128<<20),"cache size");
            b.resize(n);f.seekg(0);f.read((char*)b.data(),n);
            need(f.good() && header(b),"cache header");
        }else need(mode=="empty","cache mode");
        VkPipelineCacheCreateInfo c{VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO};
        c.initialDataSize=b.size();c.pInitialData=b.empty()?nullptr:b.data();
        VK(vkCreatePipelineCache(d,&c,nullptr,&pc));
    }
    void save(){
        if(!pc)return;
        size_t n=0;
        VK(vkGetPipelineCacheData(d,pc,&n,nullptr));need(n<=(128<<20),"excess cache size");
        if(!n){cout<<"blob 0"<<endl;return;}
        vector<uint8_t> b(n);VK(vkGetPipelineCacheData(d,pc,&n,b.data()));b.resize(n);
        need(header(b),"unusable header");
        ofstream f("output.bin",ios::binary);
        f.write((char*)b.data(),n);f.close();need(f.good(),"writing cache");cout<<"blob "<<n<<endl;
    }
    VkPipeline create(uint32_t mat,Feedback& fb,bool probe){
        VkSpecializationMapEntry entry{0,0,4};
        VkSpecializationInfo ci{1,&entry,sizeof(mat),&mat};
        VkPipelineShaderStageCreateInfo shaders[2]={
            {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,nullptr,0,VK_SHADER_STAGE_VERTEX_BIT,vs,"main",nullptr},
            {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,nullptr,0,VK_SHADER_STAGE_FRAGMENT_BIT,fs,"main",&ci}};
        VkVertexInputBindingDescription vd{0,sizeof(V),VK_VERTEX_INPUT_RATE_VERTEX};
        VkVertexInputAttributeDescription attrs[]={{0,0,VK_FORMAT_R32G32B32_SFLOAT,0},{1,0,VK_FORMAT_R32G32B32_SFLOAT,12},
                                                   {2,0,VK_FORMAT_R32G32_SFLOAT,24}};
        VkPipelineVertexInputStateCreateInfo vi{VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO,nullptr,0,1,&vd,3,attrs};
        VkPipelineInputAssemblyStateCreateInfo ia{VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
        ia.topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
        VkViewport v{0,0,W,H,0,1};VkRect2D sc{{0,0},{W,H}};
        VkPipelineViewportStateCreateInfo vp{VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO,nullptr,0,1,&v,1,&sc};
        VkPipelineRasterizationStateCreateInfo ra{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
        ra.polygonMode=VK_POLYGON_MODE_FILL;ra.lineWidth=1;
        VkPipelineMultisampleStateCreateInfo ms{VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
        ms.rasterizationSamples=VK_SAMPLE_COUNT_1_BIT;
        VkPipelineDepthStencilStateCreateInfo de{VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO};
        de.depthTestEnable=de.depthWriteEnable=VK_TRUE;de.depthCompareOp=(mat&2)?VK_COMPARE_OP_LESS:VK_COMPARE_OP_LESS_OR_EQUAL;
        VkPipelineColorBlendAttachmentState att{};
        att.colorWriteMask=15;att.blendEnable=bool(mat&1);
        att.srcColorBlendFactor=att.srcAlphaBlendFactor=VK_BLEND_FACTOR_ONE;
        att.dstColorBlendFactor=att.dstAlphaBlendFactor=VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA;
        VkPipelineColorBlendStateCreateInfo blend{VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
        blend.attachmentCount=1;blend.pAttachments=&att;
        VkPipelineRenderingCreateInfo ri{VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO};
        ri.pNext=&fb.info;ri.colorAttachmentCount=1;ri.pColorAttachmentFormats=&RGBA;ri.depthAttachmentFormat=Z;
        VkGraphicsPipelineCreateInfo p{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,&ri};
        if(probe)p.flags=VK_PIPELINE_CREATE_FAIL_ON_PIPELINE_COMPILE_REQUIRED_BIT;
        p.stageCount=2;p.pStages=shaders;p.pVertexInputState=&vi;p.pInputAssemblyState=&ia;
        p.pViewportState=&vp;p.pRasterizationState=&ra;p.pMultisampleState=&ms;p.pDepthStencilState=&de;
        p.pColorBlendState=&blend;p.layout=pl;
        VkPipeline out{};
        VkResult rc=vkCreateGraphicsPipelines(d,pc,1,&p,nullptr,&out);
        if(rc==VK_PIPELINE_COMPILE_REQUIRED && probe){need(!out,"compile required with handle");return {};}
        need(rc==VK_SUCCESS && out,"create pipeline "+to_string(rc));return out;
    }
    static double cpu(clockid_t clock=CLOCK_THREAD_CPUTIME_ID){
        timespec ts{};need(clock_gettime(clock,&ts)==0,"CPU clock");return ts.tv_sec*1.e6+ts.tv_nsec*.001;
    }
    Stamp draw(VkPipeline p){
        Stamp st;
        double a=us();
        begin();
        if(timer){
            vkCmdResetQueryPool(cmd,timer,0,2);vkCmdWriteTimestamp(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,timer,0);
        }
        barrier(target,COLOR,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,
                VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,0,VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
                VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT|VK_ACCESS_COLOR_ATTACHMENT_READ_BIT);
        barrier(depth,DEPTH,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL,
                VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,0,VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT|VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT,
                VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT|VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT);
        VkRenderingAttachmentInfo col{VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO};
        col.imageView=target.view;col.imageLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
        col.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR;col.storeOp=VK_ATTACHMENT_STORE_OP_STORE;
        col.clearValue.color={{.012f,.024f,.051f,0.f}};
        VkRenderingAttachmentInfo z{VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO};
        z.imageView=depth.view;z.imageLayout=VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
        z.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR;z.storeOp=VK_ATTACHMENT_STORE_OP_STORE;
        z.clearValue.depthStencil={1,0};
        VkRenderingInfo ri{VK_STRUCTURE_TYPE_RENDERING_INFO};
        ri.renderArea.extent={W,H};ri.layerCount=1;ri.colorAttachmentCount=1;ri.pColorAttachments=&col;ri.pDepthAttachment=&z;
        vkCmdBeginRendering(cmd,&ri);
        vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,p);
        vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,pl,0,1,&ds,0,nullptr);
        VkDeviceSize off=0;vkCmdBindVertexBuffers(cmd,0,1,&verts.b,&off);
        vkCmdBindIndexBuffer(cmd,inds.b,0,VK_INDEX_TYPE_UINT16);
        vkCmdDrawIndexed(cmd,count,15,0,0,0);
        vkCmdEndRendering(cmd);
        if(timer)vkCmdWriteTimestamp(cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,timer,1);
        double b=us();st.record=b-a;
        go();double e=us();st.submit=e-b;st.frame=e-a;
        if(timer){
            uint64_t stamps[2]={};
            VK(vkGetQueryPoolResults(d,timer,0,2,sizeof(stamps),stamps,sizeof(uint64_t),VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WAIT_BIT));
            auto difference=(stamps[1]-stamps[0]) & (~uint64_t(0)>>(64-bits));
            st.gpu=difference*(double)props.limits.timestampPeriod/1000.;
        }
        return st;
    }
    pair<uint64_t,uint64_t> inspect(bool picture){
        begin();
        barrier(target,COLOR,VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT,
                VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_READ_BIT);
        barrier(depth,DEPTH,VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT|VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT,
                VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_READ_BIT);
        VkBufferImageCopy b{};b.imageSubresource={COLOR,0,0,1};b.imageExtent={W,H,1};
        vkCmdCopyImageToBuffer(cmd,target.b,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,pixels.b,1,&b);
        b.bufferOffset=W*H*4;b.imageSubresource.aspectMask=DEPTH;
        vkCmdCopyImageToBuffer(cmd,depth.b,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,pixels.b,1,&b);
        VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER,nullptr,VK_ACCESS_TRANSFER_WRITE_BIT,VK_ACCESS_HOST_READ_BIT};
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,nullptr,0,nullptr);
        go();
        const uint32_t* raw=(const uint32_t*)pixels.p;
        auto hash=[](const uint32_t* words){
            uint64_t a=14695981039346656037ull;
            for(unsigned i=0;i<W*H;i++){a^=words[i];a*=1099511628211ull;}
            return a;
        };
        unsigned filled=0;
        for(unsigned i=0;i<W*H;i++){
            bool hit=bool(raw[i]>>24);
            uint32_t u=raw[i+W*H];
            need((u<0x3f800000u)==hit && u<=0x3f800000u,"depth and color coverage disagree");
            filled+=hit;
        }
        need(filled>W*H/6 && filled<W*H*8/10,"invalid scene");
        if(picture){
            ofstream f("scene.ppm",ios::binary);
            f<<"P6\n"<<W<<" "<<H<<"\n255\n";
            for(unsigned i=0;i<W*H;i++)f.write((const char*)(raw+i),3);
            f.close();need(f.good(),"picture");
        }
        return {hash(raw),hash(raw+W*H)};
    }
    void close(){
        VK(vkDeviceWaitIdle(d));
        if(pc)vkDestroyPipelineCache(d,pc,nullptr);
        vkDestroyPipelineLayout(d,pl,nullptr);
        vkDestroyShaderModule(d,vs,nullptr);vkDestroyShaderModule(d,fs,nullptr);
        vkDestroyDescriptorPool(d,sp,nullptr);vkDestroyDescriptorSetLayout(d,sl,nullptr);
        vkDestroySampler(d,sampler,nullptr);
        for(auto& x:{verts,inds,stage,pixels}){
            vkUnmapMemory(d,x.mem);vkDestroyBuffer(d,x.b,nullptr);vkFreeMemory(d,x.mem,nullptr);
        }
        for(auto& x:{pattern,target,depth}){
            vkDestroyImageView(d,x.view,nullptr);vkDestroyImage(d,x.b,nullptr);vkFreeMemory(d,x.mem,nullptr);
        }
        if(timer)vkDestroyQueryPool(d,timer,nullptr);
        vkDestroyFence(d,fence,nullptr);vkDestroyCommandPool(d,pool,nullptr);
        vkDestroyDevice(d,nullptr);vkDestroyInstance(inst,nullptr);
    }
};
int main(int argc,char** argv)try{
    umask(0077);
    need(getuid()!=0 && getuid()==geteuid() && argc==4,"inspect MODE ACTION COUNT");
    string mode=argv[1],action=argv[2];
    uint32_t n=stoul(argv[3]);
    bool probe=action=="probe",pack=action=="ahead",verify=action=="check";
    need((probe||pack||verify||action=="draw") && n>=1 && n<=128,"action");
    cout.precision(10);
    Studio s;double t0=us();
    s.init();
    if(probe && !s.canProbe){cout<<"unsupported\n";s.close();return 0;}
    s.mesh();s.layout();
    double t1=us();s.makeCache(mode);
    cout<<"setup "<<t1-t0<<' '<<us()-t1<<endl;
    vector<VkPipeline> pipes(n);
    auto obtain=[&](unsigned i){
        unsigned key=(i*59u+31u)%128u;
        Feedback f;
        auto oc=Studio::cpu(CLOCK_PROCESS_CPUTIME_ID),start=Studio::cpu(),a=us();
        VkPipeline p=s.create(key,f,probe);
        auto wall=us()-a,work=Studio::cpu()-start,total=Studio::cpu(CLOCK_PROCESS_CPUTIME_ID)-oc;
        cout<<"pipe "<<i<<' '<<key<<' '<<wall<<' '<<work<<' '<<total<<' '<<bool(p);
        if(p)f.print();
        cout<<'\n';pipes[i]=p;
    };
    double before=us();
    if(pack)for(unsigned i=0;i<n;i++)obtain(i);
    for(unsigned i=0;i<n;i++){
        if(!pack)obtain(i);
        if(!probe){
            pair<uint64_t,uint64_t> image{},check{};
            for(int j=0;j<3;j++){
                auto start=Studio::cpu(),process=Studio::cpu(CLOCK_PROCESS_CPUTIME_ID);
                Stamp f=s.draw(pipes[i]);
                auto cpu=Studio::cpu()-start,total=Studio::cpu(CLOCK_PROCESS_CPUTIME_ID)-process;
                cout<<"draw "<<i<<' '<<j<<' '<<f.frame<<' '<<f.record<<' '<<f.submit<<' '<<f.gpu<<' '<<cpu<<' '<<total<<'\n';
                if(verify||j==2){
                    image=s.inspect(verify && i==0 && j==2);
                    if(verify && j!=0)need(check==image,"warm pixels changed");
                    check=image;
                }
            }
            cout<<"result "<<i<<' '<<image.first<<' '<<image.second<<'\n';
        }
    }
    auto stop=us();
    s.save();auto saved=us();
    for(auto p:pipes)if(p)vkDestroyPipeline(s.d,p,nullptr);
    s.close();
    struct rusage ru{};need(getrusage(RUSAGE_SELF,&ru)==0,"rusage");cout<<"rss "<<ru.ru_maxrss<<' '<<ru.ru_majflt<<' '<<ru.ru_minflt<<'\n';
    cout<<"done "<<stop-before<<' '<<saved-stop<<' '<<us()-t0<<endl;
    return 0;
}catch(const exception& e){cerr<<e.what()<<endl;return 1;}
