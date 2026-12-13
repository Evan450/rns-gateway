// gw_dns.h - the booth's captive-portal DNS: every name is the box.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Phones that join the booth's WiFi look up a connectivity-check name
// (connectivitycheck.gstatic.com, captive.apple.com, ...) and then fetch it.
// Answering every A query with the box's own address sends that fetch to the
// box's web server, which redirects it to the booth page, and the phone shows
// the page as a sign-in sheet. The box is not an internet hotspot, so there is
// nothing else a name could usefully resolve to.
//
// Only the packet logic lives here, so it can be tested on the PC; the socket
// loop is in main/net.c.
#pragma once
#include <stddef.h>
#include <stdint.h>

#define GW_DNS_MAX 512    // classic DNS over UDP: nothing bigger is sent without EDNS
#define GW_DNS_TTL 30     // seconds: short, so a phone that leaves the booth forgets quickly

// Build the reply to one query. ip is the box's IPv4 address in network byte
// order. Returns the reply's length, or 0 when the packet should be ignored
// (too short, a response, malformed, not a standard query).
//
//   A, class IN      -> one answer: ip
//   anything else    -> no answers, NOERROR (AAAA included: the booth has no IPv6)
//   opcode not QUERY -> NOTIMP
size_t gw_dns_reply(const uint8_t *q, size_t qlen, uint32_t ip, uint8_t *out, size_t cap);
