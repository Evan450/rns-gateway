// gw_rns.cpp - the firmware's bridge to microReticulum, and its on-chip known-answer checks.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// The selftest proves the Reticulum cryptography computes, on this chip and
// compiler, exactly what Python RNS computes. Any byte-order, alignment or
// compiler difference would surface here before it surfaces as "the network
// ignores us". The expected values come from rns_vectors.h, which
// sim/rns_vectors.py generates with Python RNS.
#include "gw_rns.h"

#include <cstring>

#include "esp_log.h"
#include "esp_timer.h"

#include <microReticulum/Bytes.h>
#include <microReticulum/Link.h>         // Destination.h needs the complete Link type
#include <microReticulum/Destination.h>
#include <microReticulum/Identity.h>
#include <microReticulum/Cryptography/Random.h>
#include <microReticulum/Cryptography/Stamps.h>
#include <microReticulum/Cryptography/X25519.h>

#include "rns_vectors.h"

static const char *TAG = "rns";

namespace {

int s_failed = 0;

void report(const char *what, bool ok, const char *detail = "")
{
    if (!ok) s_failed++;
    ESP_LOGI(TAG, "RNS selftest %s %s%s%s", what, ok ? "ok" : "FAIL", *detail ? " " : "", detail);
}

}  // namespace

extern "C" bool gw_rns_selftest(void)
{
    using RNS::Bytes;
    namespace Stamps = RNS::Cryptography::Stamps;
    s_failed = 0;

    try {
        RNS::Identity id(false);
        report("load_key", id.load_private_key(Bytes(RNSV_PRV, sizeof RNSV_PRV)));
        report("public_key", id.get_public_key() == Bytes(RNSV_PUB, sizeof RNSV_PUB));
        report("identity_hash", id.hash() == Bytes(RNSV_IDENTITY_HASH, sizeof RNSV_IDENTITY_HASH),
               id.hash().toHex().c_str());

        Bytes dest = RNS::Destination::hash(id, RNSV_APP, RNSV_ASPECTS);
        report("destination_hash", dest == Bytes(RNSV_DEST_HASH, sizeof RNSV_DEST_HASH), dest.toHex().c_str());
        Bytes name = RNS::Destination::name_hash(RNSV_APP, RNSV_ASPECTS);
        report("name_hash", name == Bytes(RNSV_NAME_HASH, sizeof RNSV_NAME_HASH));

        // Ed25519 signatures are deterministic, so ours must equal Python's byte for byte
        Bytes msg(RNSV_MESSAGE);
        Bytes sig = id.sign(msg);
        report("ed25519_sign", sig == Bytes(RNSV_SIGNATURE, sizeof RNSV_SIGNATURE));
        report("ed25519_verify", id.validate(Bytes(RNSV_SIGNATURE, sizeof RNSV_SIGNATURE), msg));
        // (copies via a raw buffer: Bytes::writable() hands back fresh storage
        // rather than copying shared data)
        uint8_t raw[64];
        memcpy(raw, RNSV_SIGNATURE, sizeof raw);
        raw[0] ^= 0x01;
        report("ed25519_rejects_forgery", !id.validate(Bytes(raw, sizeof raw), msg));

        auto x = RNS::Cryptography::X25519PrivateKey::from_private_bytes(Bytes(RNSV_PRV, 32));
        report("x25519_exchange", x->exchange(Bytes(RNSV_PEER_PUB, sizeof RNSV_PEER_PUB)) ==
                                      Bytes(RNSV_SHARED, sizeof RNSV_SHARED));

        // A stamp Python mined for this destination's announce must validate here
        Bytes material = dest + id.get_public_key() + name;
        Bytes wb = Stamps::stamp_workblock(material);
        Bytes pystamp(RNSV_STAMP, sizeof RNSV_STAMP);
        report("stamp_python_valid", Stamps::stamp_valid(pystamp, RNSV_STAMP_COST, wb));
        report("stamp_python_value", Stamps::stamp_value(wb, pystamp) == RNSV_STAMP_VALUE);
        memcpy(raw, RNSV_STAMP, sizeof RNSV_STAMP);
        raw[0] ^= 0x80;
        report("stamp_rejects_tampered", !Stamps::stamp_valid(Bytes(raw, sizeof RNSV_STAMP), RNSV_STAMP_COST, wb));

        // Mine one here; the test hands it to Python RNS to check (rns_vectors.py --check)
        Bytes stamp;
        double value = 0;
        uint32_t rounds = 0;
        int64_t t0 = esp_timer_get_time();
        bool mined = Stamps::mine_stamp(wb, 10.0, 14, []() { return false; }, stamp, value, rounds);
        int64_t us = esp_timer_get_time() - t0;
        char detail[320];   // material alone is 180 hex characters
        snprintf(detail, sizeof detail, "material=%s stamp=%s value=%.2f rounds=%lu us=%lld",
                 material.toHex().c_str(), stamp.toHex().c_str(), value, (unsigned long)rounds, (long long)us);
        report("stamp_mined", mined && Stamps::stamp_valid(stamp, 10.0, wb), detail);

        // The hardware RNG feeds every key; two draws must differ
        Bytes r1 = RNS::Cryptography::random(32), r2 = RNS::Cryptography::random(32);
        report("random", r1.size() == 32 && !(r1 == r2));
    }
    catch (const std::exception &e) {
        report("exception", false, e.what());
    }

    ESP_LOGI(TAG, "RNS selftest done failed=%d (vectors from Python RNS %s)", s_failed, RNSV_RNS_VERSION);
    return s_failed == 0;
}
