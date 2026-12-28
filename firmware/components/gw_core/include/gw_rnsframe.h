// gw_rnsframe.h - is a frame long enough to be a Reticulum packet?
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Every interface checks this before a frame reaches the stack. microReticulum's
// Transport::inbound() takes a lock that holds back its housekeeping (link
// upkeep, receipt timeouts, announce retransmits, path requests, stamp mining),
// then unpacks the packet, and returns early without releasing the lock if the
// unpack fails (microReticulum issue 123). A frame too short for its header is
// such a failure, so one stray frame from a booth visitor, the uplink or LoRa
// noise could stall the node until some later good packet released the lock.
// Patch 0007 releases it on every way out; this check keeps short frames from
// getting that far at all, the way Python RNS's Packet.unpack() would reject
// them.
//
// The header: two bytes of flags and hops, a destination hash (16 bytes), a
// context byte. A header-2 packet (flags bit 6) carries a transport id of 16
// bytes before the destination, so it needs 35. Nothing here uses interface
// access codes, so the flags byte is read as it arrives.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GW_RNS_HEADER_MIN 19   // 2 + 16 + 1: microReticulum's Type::Reticulum::HEADER_MINSIZE
#define GW_RNS_HEADER_MAX 35   // 2 + 16 + 16 + 1: HEADER_MAXSIZE, for header-2 packets
#define GW_RNS_FLAG_HEADER_2 0x40

// True if the frame is long enough for the header its flags byte announces.
bool gw_rns_frame_ok(const uint8_t *frame, size_t len);

#ifdef __cplusplus
}
#endif
