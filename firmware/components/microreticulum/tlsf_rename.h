// tlsf_rename.h - keep microReticulum's bundled TLSF apart from ESP-IDF's heap TLSF.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Both define tlsf_free() and friends with C linkage, and ESP-IDF's take
// different arguments (tlsf_create_with_pool has a third), so dropping the
// bundled copy would bind microReticulum's pool allocator to the wrong
// functions. Force-included into every file of this component; generated
// from the bundled tlsf.h/tlsf.c names.
#pragma once
#define tlsf_add_pool rns_tlsf_add_pool
#define tlsf_align_size rns_tlsf_align_size
#define tlsf_alloc_overhead rns_tlsf_alloc_overhead
#define tlsf_block_size rns_tlsf_block_size
#define tlsf_block_size_max rns_tlsf_block_size_max
#define tlsf_block_size_min rns_tlsf_block_size_min
#define tlsf_check rns_tlsf_check
#define tlsf_check_pool rns_tlsf_check_pool
#define tlsf_create rns_tlsf_create
#define tlsf_create_with_pool rns_tlsf_create_with_pool
#define tlsf_destroy rns_tlsf_destroy
#define tlsf_free rns_tlsf_free
#define tlsf_get_pool rns_tlsf_get_pool
#define tlsf_malloc rns_tlsf_malloc
#define tlsf_memalign rns_tlsf_memalign
#define tlsf_pool_overhead rns_tlsf_pool_overhead
#define tlsf_realloc rns_tlsf_realloc
#define tlsf_remove_pool rns_tlsf_remove_pool
#define tlsf_size rns_tlsf_size
#define tlsf_walk_pool rns_tlsf_walk_pool
