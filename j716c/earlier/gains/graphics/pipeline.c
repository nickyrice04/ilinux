// Controlled compute dependencies through a native development build of VKD3D-Proton.
// Vulkan device identity and D3D feature level are required. No window or game assets.
#define _POSIX_C_SOURCE 200809L
#define INITGUID
#include <vkd3d.h>
#include <vkd3d_device_vkd3d_ext.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <errno.h>
#include "kernel.h"

#define MAX_LISTS 12
#define TRY(expr) do { HRESULT code=(expr); if(FAILED(code)){ \
    fprintf(stderr,"%d failed with %08x\n",__LINE__,(unsigned)code);exit(12);}}while(0)
#define CHECK(expr) do { if(!(expr)){fprintf(stderr,"%d check failed\n",__LINE__);exit(13);}}while(0)

static ID3D12Device *device;
static ID3D12CommandQueue *queue;
static ID3D12RootSignature *signature;
static ID3D12PipelineState *state;
static ID3D12Fence *fence;
static ID3D12DescriptorHeap *heap;
static ID3D12CommandAllocator *allocs[MAX_LISTS];
static ID3D12GraphicsCommandList *lists[MAX_LISTS];
static ID3D12Resource *input,*gpu,*output;
static uint32_t lanes,bytes;
static uint64_t serial;
static uint64_t ns(clockid_t clk){
    struct timespec ts;
    CHECK(!clock_gettime(clk,&ts));
    return ts.tv_sec*UINT64_C(1000000000)+ts.tv_nsec;
}
static uint64_t now(void){return ns(CLOCK_MONOTONIC);}
static void wait_until(uint64_t t) {
    struct timespec deadline={.tv_sec=t/1000000000,.tv_nsec=t%1000000000};
    int rc;
    do rc=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&deadline,NULL);while(rc==EINTR);
    CHECK(!rc);
}
static ID3D12Resource *buffer(D3D12_HEAP_TYPE heap,D3D12_RESOURCE_STATES initial){
    D3D12_HEAP_PROPERTIES props={.Type=heap,.CreationNodeMask=1,.VisibleNodeMask=1};
    D3D12_RESOURCE_DESC desc={.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER,.Width=bytes,
        .Height=1,.DepthOrArraySize=1,.MipLevels=1,.Format=DXGI_FORMAT_UNKNOWN,
        .SampleDesc.Count=1,.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR,
        .Flags=heap==D3D12_HEAP_TYPE_DEFAULT?D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS:D3D12_RESOURCE_FLAG_NONE};
    ID3D12Resource *ptr=NULL;
    TRY(ID3D12Device_CreateCommittedResource(device,&props,D3D12_HEAP_FLAG_NONE,&desc,initial,NULL,
                                           &IID_ID3D12Resource,(void**)&ptr));
    return ptr;
}
static void setup(int count,VkPhysicalDeviceProperties *props){
    TRY(D3D12CreateDevice(NULL,D3D_FEATURE_LEVEL_12_0,&IID_ID3D12Device,(void**)&device));
    ID3D12DeviceExt *ext=NULL;
    TRY(ID3D12Device_QueryInterface(device,&IID_ID3D12DeviceExt,(void**)&ext));
    VkInstance instance;VkPhysicalDevice physical;VkDevice native;
    TRY(ID3D12DeviceExt_GetVulkanHandles(ext,&instance,&physical,&native));
    CHECK(instance && physical && native);
    vkGetPhysicalDeviceProperties(physical,props);
    CHECK(strstr(props->deviceName,"Apple M5 Max") && props->apiVersion>=VK_API_VERSION_1_3);
    ID3D12DeviceExt_Release(ext);

    D3D12_COMMAND_QUEUE_DESC qdesc={.Type=D3D12_COMMAND_LIST_TYPE_DIRECT};
    TRY(ID3D12Device_CreateCommandQueue(device,&qdesc,&IID_ID3D12CommandQueue,(void**)&queue));
    TRY(ID3D12Device_CreateFence(device,0,D3D12_FENCE_FLAG_NONE,&IID_ID3D12Fence,(void**)&fence));
    D3D12_DESCRIPTOR_RANGE range={.RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_UAV,.NumDescriptors=1};
    D3D12_ROOT_PARAMETER parameters[2]={
        {.ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE,.DescriptorTable={1,&range},
         .ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL},
        {.ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS,
         .Constants={.ShaderRegister=0,.RegisterSpace=0,.Num32BitValues=1},
         .ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL}};
    D3D12_ROOT_SIGNATURE_DESC desc={.NumParameters=2,.pParameters=parameters};
    ID3DBlob *blob=NULL,*error=NULL;
    TRY(D3D12SerializeRootSignature(&desc,D3D_ROOT_SIGNATURE_VERSION_1,&blob,&error));
    TRY(ID3D12Device_CreateRootSignature(device,0,ID3D10Blob_GetBufferPointer(blob),ID3D10Blob_GetBufferSize(blob),
                                        &IID_ID3D12RootSignature,(void**)&signature));
    ID3D10Blob_Release(blob);
    if(error)ID3D10Blob_Release(error);
    D3D12_COMPUTE_PIPELINE_STATE_DESC desc2={.pRootSignature=signature,.CS={.pShaderBytecode=kernel,
            .BytecodeLength=sizeof(kernel)}};
    TRY(ID3D12Device_CreateComputePipelineState(device,&desc2,&IID_ID3D12PipelineState,(void**)&state));
    for(int i=0;i<count;i++){
        TRY(ID3D12Device_CreateCommandAllocator(device,D3D12_COMMAND_LIST_TYPE_DIRECT,
            &IID_ID3D12CommandAllocator,(void**)&allocs[i]));
        TRY(ID3D12Device_CreateCommandList(device,0,D3D12_COMMAND_LIST_TYPE_DIRECT,allocs[i],NULL,
                 &IID_ID3D12GraphicsCommandList,(void**)&lists[i]));
        TRY(ID3D12GraphicsCommandList_Close(lists[i]));
    }
    input=buffer(D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    gpu=buffer(D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
    output=buffer(D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    D3D12_DESCRIPTOR_HEAP_DESC hd={.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,
                                  .NumDescriptors=1,.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE};
    TRY(ID3D12Device_CreateDescriptorHeap(device,&hd,&IID_ID3D12DescriptorHeap,(void**)&heap));
    D3D12_UNORDERED_ACCESS_VIEW_DESC view={.Format=DXGI_FORMAT_R32_UINT,
            .ViewDimension=D3D12_UAV_DIMENSION_BUFFER,.Buffer.NumElements=lanes};
    ID3D12Device_CreateUnorderedAccessView(device,gpu,NULL,&view,
        ID3D12DescriptorHeap_GetCPUDescriptorHandleForHeapStart(heap));
}
static ID3D12GraphicsCommandList* open_list(int i) {
    TRY(ID3D12CommandAllocator_Reset(allocs[i]));
    TRY(ID3D12GraphicsCommandList_Reset(lists[i],allocs[i],NULL));
    return lists[i];
}
static void send(ID3D12GraphicsCommandList *list){
    TRY(ID3D12GraphicsCommandList_Close(list));
    ID3D12CommandList *c=(ID3D12CommandList*)list;
    ID3D12CommandQueue_ExecuteCommandLists(queue,1,&c);
}
static void sync_gpu(void){
    serial++;
    TRY(ID3D12CommandQueue_Signal(queue,fence,serial));
    TRY(ID3D12Fence_SetEventOnCompletion(fence,serial,NULL));
    CHECK(ID3D12Fence_GetCompletedValue(fence)==serial);
    TRY(ID3D12Device_GetDeviceRemovedReason(device));
}
static void change(ID3D12GraphicsCommandList *c,D3D12_RESOURCE_STATES from,D3D12_RESOURCE_STATES to) {
    D3D12_RESOURCE_BARRIER barrier={.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION,
        .Transition={gpu,D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES,from,to}};
    ID3D12GraphicsCommandList_ResourceBarrier(c,1,&barrier);
}
static uint32_t seed(uint32_t i){return 0x24f617b9u+i*0x9651f8c3u;}
static uint32_t mask(uint32_t i){return i*0x9e3779b9u+0x517cc1b7u;}
static uint32_t salt(uint32_t step){return 0x1534c7fbu*step+0x97b47d2du;}
static uint32_t rol(uint32_t n,uint32_t s){return (n<<(s&31))|(n>>((0u-s)&31));}
static void upload(void) {
    uint32_t *values;
    D3D12_RANGE empty={0};
    TRY(ID3D12Resource_Map(input,0,&empty,(void**)&values));
    for(uint32_t i=0;i<lanes;i++)values[i]=seed(i);
    ID3D12Resource_Unmap(input,0,NULL);
    ID3D12GraphicsCommandList *c=open_list(0);
    ID3D12GraphicsCommandList_CopyBufferRegion(c,gpu,0,input,0,bytes);
    change(c,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    send(c);sync_gpu();
}
static void dispatch(int mode,int depth,uint32_t index) {
    ID3D12GraphicsCommandList *c=NULL;
    D3D12_RESOURCE_BARRIER barrier={.Type=D3D12_RESOURCE_BARRIER_TYPE_UAV,.UAV={gpu}};
    for(int i=0;i<depth;i++){
        if(i==0 || mode!=2) {
            c=open_list(i);
            ID3D12GraphicsCommandList_SetComputeRootSignature(c,signature);
            ID3D12GraphicsCommandList_SetPipelineState(c,state);
            ID3D12GraphicsCommandList_SetDescriptorHeaps(c,1,&heap);
            ID3D12GraphicsCommandList_SetComputeRootDescriptorTable(c,0,
                ID3D12DescriptorHeap_GetGPUDescriptorHandleForHeapStart(heap));
        }
        ID3D12GraphicsCommandList_SetComputeRoot32BitConstant(c,1,salt(index+i),0);
        ID3D12GraphicsCommandList_Dispatch(c,lanes/128,1,1);
        ID3D12GraphicsCommandList_ResourceBarrier(c,1,&barrier);
        if(mode!=2 || i==depth-1)send(c);
        if(mode==0 || i==depth-1)sync_gpu();
    }
}
static uint64_t verify(uint32_t total) {
    ID3D12GraphicsCommandList *c=open_list(0);
    change(c,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    ID3D12GraphicsCommandList_CopyBufferRegion(c,output,0,gpu,0,bytes);
    send(c);sync_gpu();
    D3D12_RANGE range={0,bytes};
    const uint32_t *data;
    TRY(ID3D12Resource_Map(output,0,&range,(void**)&data));
    // Rotation distributes over XOR. For each repeated lane mask, 64 contributions cancel in pairs.
    uint32_t factor=0;
    for(uint32_t step=0;step<total;step++)factor=rol(factor,7)^salt(step);
    uint64_t hash=14695981039346656037ull;
    for(uint32_t i=0;i<lanes;i++){
        uint32_t a=rol(seed(i),7*total)^factor;
        for(uint32_t k=0;k<total%64;k++)a^=rol(mask(i),k*7);
        if(i<8){
            uint32_t direct=seed(i);
            for(uint32_t k=0;k<total;k++)direct=rol(direct,7)^mask(i)^salt(k);
            CHECK(direct==a);
        }
        CHECK(data[i]==a);
        hash=(hash^data[i])*1099511628211ull;
    }
    D3D12_RANGE empty={0};
    ID3D12Resource_Unmap(output,0,&empty);
    return hash;
}
static void cleanup(int count){
    ID3D12DescriptorHeap_Release(heap);
    ID3D12Resource_Release(output);
    ID3D12Resource_Release(input);
    ID3D12Resource_Release(gpu);
    for(int i=0;i<count;i++){
        ID3D12GraphicsCommandList_Release(lists[i]);
        ID3D12CommandAllocator_Release(allocs[i]);
    }
    ID3D12PipelineState_Release(state);ID3D12RootSignature_Release(signature);
    ID3D12Fence_Release(fence);ID3D12CommandQueue_Release(queue);
    ID3D12Device_Release(device);
}
int main(int argc,char**argv) {
    CHECK(argc==6);
    int mode=atoi(argv[1]),groups=atoi(argv[2]),depth=atoi(argv[3]),frames=atoi(argv[4]),hz=atoi(argv[5]);
    CHECK(mode>=0 && mode<=2 && groups>0 && groups<=8192 && frames>0 && frames<=12000);
    CHECK(depth>=1 && depth<=MAX_LISTS && (hz==0||hz==120));
    uint64_t (*times)[2]=calloc(frames,sizeof(*times));CHECK(times);
    lanes=groups*128;bytes=lanes*4;
    uint64_t origin=now();
    VkPhysicalDeviceProperties properties;
    setup(depth,&properties);
    upload();
    dispatch(mode,depth,0);
    uint64_t before=ns(CLOCK_PROCESS_CPUTIME_ID),start=now();
    for(int i=0;i<frames;i++){
        if(hz)wait_until(start+i*UINT64_C(1000000000)/hz);
        times[i][0]=now()-start;
        dispatch(mode,depth,(i+1)*depth);
        times[i][1]=now()-start;
    }
    uint64_t work=now()-start,busy=ns(CLOCK_PROCESS_CPUTIME_ID)-before,waits=serial;
    uint64_t output_hash=verify((frames+1)*depth);
    cleanup(depth);
    printf("{\"name\":\"%s\",\"api\":%u,\"mode\":%d,\"depth\":%d,\"groups\":%d,\"frames\":%d,"
           "\"hz\":%d,\"setup\":%" PRIu64 ",\"ns\":%" PRIu64 ",\"cpu\":%" PRIu64 ",\"fences\":%" PRIu64
           ",\"hash\":\"%016"PRIx64"\",\"times\":[",properties.deviceName,properties.apiVersion,mode,depth,
           groups,frames,hz,start-origin,work,busy,waits,output_hash);
    for(int i=0;i<frames;i++)printf("%s[%" PRIu64 ",%" PRIu64 "]",i?",":"",times[i][0],times[i][1]);
    puts("]}");
    free(times);
    return fflush(stdout)||ferror(stdout);
}
