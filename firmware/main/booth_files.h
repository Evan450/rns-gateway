// booth_files.h - the booth's web page, packed into flash by pack_booth.py.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#pragma once
#include <stdint.h>

typedef struct {
    const char *path;      // "/index.html", "/rns/client.js", ...
    const char *type;      // Content-Type
    const char *etag;      // quoted, from the uncompressed file's SHA-256
    const uint8_t *gz;     // the file, gzipped
    uint32_t len;          // bytes in gz
} gw_booth_file_t;

extern const gw_booth_file_t gw_booth_files[];
extern const unsigned gw_booth_nfiles;
extern const unsigned gw_booth_raw_bytes;
