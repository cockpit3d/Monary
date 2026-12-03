#include "randomx.h"
#include <cstddef>
static randomx_cache* cache=nullptr;
static randomx_vm* vm=nullptr;
extern "C" void rx_free(){
 if(vm){randomx_destroy_vm(vm);vm=nullptr;}
 if(cache){randomx_release_cache(cache);cache=nullptr;}
}
extern "C" int rx_init(const void* key,size_t length){
 rx_free();cache=randomx_alloc_cache(RANDOMX_FLAG_DEFAULT);
 if(!cache)return 1;
 randomx_init_cache(cache,key,length);
 vm=randomx_create_vm(RANDOMX_FLAG_DEFAULT,cache,nullptr);
 if(!vm){rx_free();return 2;}return 0;
}
extern "C" int rx_hash(const void* in,size_t length,void* out){
 if(!vm)return 1;randomx_calculate_hash(vm,in,length,out);return 0;
}
