#include "randomx.h"
#include <thread>
#include <vector>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <sys/mman.h>
#include <pthread.h>
extern int mem_prefetch_mode;

static randomx_dataset* dataset=nullptr;
static randomx_flags flags;
extern "C" void set_prefetch(int mode){mem_prefetch_mode=mode;}
extern "C" int init_engine(const void* seed, int threads){
 flags=randomx_get_flags();mem_prefetch_mode=1;
 auto cache=randomx_alloc_cache(flags);if(!cache)return 1;
 randomx_init_cache(cache,seed,32);
 if(!dataset)dataset=randomx_alloc_dataset(RANDOMX_FLAG_DEFAULT);
 if(!dataset){randomx_release_cache(cache);return 2;}
 auto n=randomx_dataset_item_count();auto a=(uintptr_t)randomx_get_dataset_memory(dataset),b=a+n*64;
 constexpr uintptr_t page=2*1024*1024;
 auto lo=(a+page-1)&~(page-1),hi=b&~(page-1);
 if(hi>lo)madvise((void*)lo,hi-lo,MADV_HUGEPAGE);
 std::vector<std::thread> v;
 for(int i=0;i<threads;i++)v.emplace_back([=]{auto x=n*i/threads,y=n*(i+1)/threads;randomx_init_dataset(dataset,cache,x,y-x);});
 for(auto&t:v)t.join();randomx_release_cache(cache);
 return 0;
}
extern "C" void* new_vm(int v2){
 return randomx_create_vm((randomx_flags)(flags|RANDOMX_FLAG_FULL_MEM|(v2?RANDOMX_FLAG_V2:0)),nullptr,dataset);
}
extern "C" void free_vm(void*p){if(p)randomx_destroy_vm((randomx_vm*)p);}
extern "C" int pin_cpu(int core){cpu_set_t s;CPU_ZERO(&s);CPU_SET(core,&s);return pthread_setaffinity_np(pthread_self(),sizeof(s),&s);}
extern "C" void engine_hash(void* vm,const unsigned char*blob,size_t len, unsigned char*out,int prefetch){
 mem_prefetch_mode=prefetch;randomx_calculate_hash((randomx_vm*)vm,blob,len,out);
}
extern "C" int hash_batch(void* ptr,const unsigned char*base,size_t len,size_t off,uint32_t start,uint32_t step,unsigned count,unsigned char*out){
 if(!ptr||off+4>len||!count||len>512)return -1;
 unsigned char blob[512];memcpy(blob,base,len);auto vm=(randomx_vm*)ptr;
 uint32_t nonce=start;memcpy(blob+off,&nonce,4);randomx_calculate_hash_first(vm,blob,len);
 for(unsigned i=0;i<count-1;i++){nonce+=step;memcpy(blob+off,&nonce,4);randomx_calculate_hash_next(vm,blob,len,out+i*32);}
 randomx_calculate_hash_last(vm,out+(count-1)*32);return 0;
}

extern "C" int reference_test(){
 const char key[]="test key 000",input[]="This is a test";
 const unsigned char expected[32]={0x63,0x91,0x83,0xaa,0xe1,0xbf,0x4c,0x9a,0x35,0x88,0x4c,0xb4,0x6b,0x09,0xca,0xd9,0x17,0x5f,0x04,0xef,0xd7,0x68,0x4e,0x72,0x62,0xa0,0xac,0x1c,0x2f,0x0b,0x4e,0x3f};
 auto f=randomx_get_flags();auto c=randomx_alloc_cache(f);if(!c)return 1;
 randomx_init_cache(c,key,sizeof(key)-1);auto vm=randomx_create_vm(f,c,nullptr);
 if(!vm){randomx_release_cache(c);return 2;}unsigned char hash[32];
 randomx_calculate_hash(vm,input,sizeof(input)-1,hash);randomx_destroy_vm(vm);randomx_release_cache(c);
 return memcmp(hash,expected,32)!=0;
}
