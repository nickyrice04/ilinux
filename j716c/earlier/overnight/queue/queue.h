// SPDX-License-Identifier: MIT
// Local derivative of benchmarks/match/tiles.c. Four independent jobs of
// five dependent stages. One checked completion before ANY buffer reuse.
// No dependency or final visibility barrier is removed.
#if MATCH_TILES != 4
#error "Exactly four disjoint full allocations required"
#endif
_Static_assert(STEPS >= 2, "Two persistent recordings required");
static size_t offset_for(unsigned words,unsigned which,unsigned phase){
    if(which>=4||phase>1)fail("group slot");
    // Swap physical slot pairs after every serviced tick. Identical logical
    // inputs across ticks now exercise different data in each physical slot.
    return (which^phase)*(allocation(words)/sizeof(uint32_t));
}
static uint32_t *slot(uint32_t *mapping,unsigned words,unsigned i,unsigned phase){
    return mapping+offset_for(words,i,phase);
}
static void record_group(Device *d,unsigned index,unsigned words,unsigned phase,unsigned count){
    if(index>=2 || !count || count>4)fail("record shape");
    VkCommandBuffer cb=d->cmd[index];
    const VkCommandBufferBeginInfo bi={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    VK(vkBeginCommandBuffer(cb,&bi));
    vkCmdBindPipeline(cb,VK_PIPELINE_BIND_POINT_COMPUTE,d->kernel);
    vkCmdBindDescriptorSets(cb,VK_PIPELINE_BIND_POINT_COMPUTE,d->layout,0,1,&d->set,0,NULL);
    for(unsigned i=0;i<count;i++){
        Params p=make_params(words,100+i%2);
        p.offset+=offset_for(words,i,phase);
        if((p.offset+(uint64_t)STEPS*p.stride+words+GUARD)*sizeof(uint32_t)>MATCH_TILES*allocation(words))
            fail("mapping overflow");
        for(unsigned j=0;j<STEPS;j++){
            p.step=j;
            vkCmdPushConstants(cb,d->layout,VK_SHADER_STAGE_COMPUTE_BIT,0,sizeof(p),&p);
            vkCmdDispatch(cb,words/LANES,1,1);
            const VkBufferMemoryBarrier written={
                .sType=VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER,
                .srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,
                .dstAccessMask=VK_ACCESS_HOST_READ_BIT | VK_ACCESS_SHADER_READ_BIT,
                .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,
                .dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,
                .buffer=d->buffer,
                .offset=(p.offset+(j+1)*p.stride)*sizeof(uint32_t),.size=words*sizeof(uint32_t)};
            vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT|VK_PIPELINE_STAGE_HOST_BIT,0,
                0,NULL,1,&written,0,NULL);
        }
    }
    VK(vkEndCommandBuffer(cb));
}
static void submit_group(Device *d,unsigned index){
    VK(vkResetFences(d->logical,1,d->fence+index));
    const VkSubmitInfo sub={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=d->cmd+index};
    VK(vkQueueSubmit(d->queue,1,&sub,d->fence[index]));
    drain(d,index,1);
    VK(vkGetFenceStatus(d->logical,d->fence[index]));
}
static void upload_group(uint32_t *map,uint32_t **ref,unsigned words,unsigned phase){
    // The original pace.c explicitly copies each 4 MiB input on every tick.
    for(unsigned i=0;i<4;i++){
        Params p=make_params(words,100+i%2);
        memcpy(slot(map,words,i,phase)+p.offset,ref[i%2]+p.offset,words*sizeof(uint32_t));
    }
}
static void verify_group(uint32_t *map,uint32_t **ref,unsigned words,unsigned phase){
    for(unsigned i=0;i<4;i++)verify(ref[i%2],slot(map,words,i,phase),words);
}
static void prepare_group(Device *d,uint32_t *map,uint32_t **ref,unsigned words){
    // Initial replay in the caller has already waited on all submissions.
    if(getenv("EYELINUX_TEST_PREFIXES")){
        uint32_t *empty=malloc(allocation(words));
        if(!empty)fail("guard oracle");
        for(unsigned n=0;n<=4;n++){
            const unsigned phase=n%2;
            memset(map,POISON,4*allocation(words));
            upload_group(map,ref,words,phase);
            VK(vkResetCommandPool(d->logical,d->pool,0));
            if(n){
                record_group(d,0,words,phase,n);
                submit_group(d,0);
            }
            for(unsigned i=0;i<4;i++){
                if(i>=n)oracle(empty,words,make_params(words,100+i%2),0);
                verify(i<n?ref[i%2]:empty,slot(map,words,i,phase),words);
            }
            // Reuse immediately after the checked drain. No outstanding work.
            upload_group(map,ref,words,1-phase);
            VK(vkResetCommandPool(d->logical,d->pool,0));
            record_group(d,1,words,1-phase,4);
            submit_group(d,1);
            verify_group(map,ref,words,1-phase);
        }
        free(empty);
        fprintf(stderr,"All five prefixes and immediate reuse verified\n");
    }
    memset(map,POISON,4*allocation(words));
    VK(vkResetCommandPool(d->logical,d->pool,0));
#if CACHE_GROUP
    record_group(d,0,words,0,4);
    record_group(d,1,words,1,4);
#endif
}
static uint64_t perform_group(Device *d,uint32_t *map,uint32_t **ref,unsigned words,
                              unsigned phase,unsigned tick){
    upload_group(map,ref,words,phase);
    uint64_t start=now();
#if !CACHE_GROUP
    VK(vkResetCommandPool(d->logical,d->pool,0));
    record_group(d,phase,words,phase,4);
#endif
    submit_group(d,phase);
    uint64_t wall=now()-start;
    for(unsigned i=0;i<4;i++){
        Params p=make_params(words,100+i%2);
        uint32_t *bank=slot(map,words,i,phase);
        for(unsigned j=1;j<=STEPS;j++){
            unsigned at=p.offset+j*p.stride+(tick*73u+j*191u+i)%words;
            if(bank[at]!=ref[i%2][at])fail("group stage mismatch");
        }
    }
    return wall;
}
