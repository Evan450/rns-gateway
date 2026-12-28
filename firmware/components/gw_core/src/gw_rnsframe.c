// gw_rnsframe.c - is a frame long enough to be a Reticulum packet? (see gw_rnsframe.h)
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_rnsframe.h"

bool gw_rns_frame_ok(const uint8_t *frame, size_t len)
{
    if (!frame || len < GW_RNS_HEADER_MIN) return false;
    if ((frame[0] & GW_RNS_FLAG_HEADER_2) && len < GW_RNS_HEADER_MAX) return false;
    return true;
}
