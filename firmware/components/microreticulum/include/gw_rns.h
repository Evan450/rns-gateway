// gw_rns.h - C interface from the firmware (C) to the Reticulum stack (C++).
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#pragma once
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

// Known-answer checks of the Reticulum cryptography on this chip, against
// values Python RNS 1.6.2 produced (sim/rns_vectors.py): identity hash,
// destination hash, Ed25519 signature, X25519 exchange, a Python-mined stamp,
// and one stamp mined here. Logs one "RNS selftest" line per check and a
// summary; returns true if every check passed.
bool gw_rns_selftest(void);

#ifdef __cplusplus
}
#endif
