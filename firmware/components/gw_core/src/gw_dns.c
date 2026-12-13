// gw_dns.c - the booth's captive-portal DNS replies (RFC 1035).
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_dns.h"
#include <string.h>

#define HDR 12

size_t gw_dns_reply(const uint8_t *q, size_t qlen, uint32_t ip, uint8_t *out, size_t cap)
{
    if (qlen < HDR || qlen > GW_DNS_MAX || cap < GW_DNS_MAX) return 0;
    if (q[2] & 0x80) return 0;                              // QR set: a response, never answer it
    unsigned opcode = (q[2] >> 3) & 0x0F;
    unsigned qdcount = (unsigned)q[4] << 8 | q[5];

    memcpy(out, q, HDR);
    out[2] = (uint8_t)(0x80 | (q[2] & 0x79) | 0x04);        // QR, keep opcode and RD, set AA
    out[3] = 0;                                             // RA 0, Z 0, RCODE 0
    memset(out + 6, 0, 6);                                  // ANCOUNT, NSCOUNT, ARCOUNT

    if (opcode != 0) {                                      // not a standard query
        out[3] = 4;                                         // NOTIMP
        out[4] = out[5] = 0;
        return HDR;
    }
    if (qdcount == 0) return 0;

    // The first question: a name made of labels, then type and class. Only
    // plain labels are legal in a query's question; a compression pointer or
    // a name running off the end makes the packet malformed.
    size_t i = HDR;
    for (;;) {
        if (i >= qlen) return 0;
        uint8_t len = q[i];
        if (len == 0) { i++; break; }
        if (len & 0xC0) return 0;
        i += 1u + len;
        if (i - HDR > 255) return 0;                        // names are at most 255 bytes
    }
    if (i + 4 > qlen) return 0;
    unsigned qtype = (unsigned)q[i] << 8 | q[i + 1];
    unsigned qclass = (unsigned)q[i + 2] << 8 | q[i + 3];
    size_t qend = i + 4;

    // Reply with only the first question, whatever QDCOUNT said: nobody sends
    // more than one, and answering one is all the RFC asks of us.
    memcpy(out + HDR, q + HDR, qend - HDR);
    out[4] = 0;
    out[5] = 1;
    size_t n = qend;
    if (qtype == 1 && (qclass == 1 || qclass == 255)) {     // A, class IN (or ANY)
        static const uint8_t rr[] = {
            0xC0, 0x0C,                                     // name: pointer to the question
            0x00, 0x01, 0x00, 0x01,                         // type A, class IN
            0x00, 0x00, GW_DNS_TTL >> 8, GW_DNS_TTL & 0xFF, // TTL
            0x00, 0x04,                                     // RDLENGTH
        };
        memcpy(out + n, rr, sizeof rr);
        n += sizeof rr;
        memcpy(out + n, &ip, 4);                            // already network order
        n += 4;
        out[7] = 1;                                         // ANCOUNT
    }
    return n;
}
