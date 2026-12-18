// D1: exact hit counts from libCacheSim's own eviction code (LRU.c, ARC.c, Belady.c).
// cachesim prints only "miss ratio %.4lf"; this driver links the same static library,
// replays the trace through cache->get() exactly as cachesim's simulator does (no
// warmup, object sizes ignored), and counts hits per window instead of rounding.
// usage: lcs_driver TRACE txt|oracleGeneral lru|arc|belady CAPACITY WINDOW
// Prints CSV: algo,capacity,window,start,requests,hits   (window = -1: total row)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "libCacheSim.h"

int main(int argc, char **argv) {
  if (argc != 6) {
    fprintf(stderr, "usage: lcs_driver TRACE txt|oracleGeneral lru|arc|belady CAP WINDOW\n");
    return 2;
  }
  const char *path = argv[1], *type = argv[2], *algo = argv[3];
  const long long cap = atoll(argv[4]), window = atoll(argv[5]);
  reader_init_param_t init = default_reader_init_params();
  init.ignore_obj_size = true;
  init.obj_id_is_num = true;
  init.obj_id_is_num_set = true;
  trace_type_e tt;
  if (strcmp(type, "txt") == 0)
    tt = PLAIN_TXT_TRACE;
  else if (strcmp(type, "oracleGeneral") == 0) {
    tt = ORACLE_GENERAL_TRACE;
    init.require_valid_next_access = true;
  } else
    return 2;
  reader_t *reader = open_trace(path, tt, &init);
  common_cache_params_t cc = default_common_cache_params();
  cc.cache_size = cap;
  cc.hashpower = 24;
  cc.consider_obj_metadata = false;
  cache_t *cache;
  if (strcmp(algo, "lru") == 0)
    cache = LRU_init(cc, NULL);
  else if (strcmp(algo, "arc") == 0)
    cache = ARC_init(cc, NULL);
  else if (strcmp(algo, "belady") == 0)
    cache = Belady_init(cc, NULL);
  else
    return 2;
  request_t *req = new_request();
  long long n = 0, hits = 0, whits = 0, wstart = 0, w = 0;
  printf("algo,capacity,window,start,requests,hits\n");
  while (read_one_req(reader, req) == 0) {
    if (req->obj_size != 1) {
      fprintf(stderr, "unexpected object size %lld at request %lld\n", (long long)req->obj_size, n);
      return 1;
    }
    int hit = cache->get(cache, req) ? 1 : 0;
    hits += hit;
    whits += hit;
    ++n;
    if (n - wstart == window) {
      printf("%s,%lld,%lld,%lld,%lld,%lld\n", algo, cap, w, wstart, n - wstart, whits);
      ++w;
      wstart = n;
      whits = 0;
    }
  }
  if (n > wstart)
    printf("%s,%lld,%lld,%lld,%lld,%lld\n", algo, cap, w, wstart, n - wstart, whits);
  printf("%s,%lld,-1,0,%lld,%lld\n", algo, cap, n, hits);
  free_request(req);
  cache->cache_free(cache);
  close_trace(reader);
  return 0;
}
