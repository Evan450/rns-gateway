// mesht.test.mjs - the home screen's Meshtastic line, from the box's /status.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import assert from "node:assert/strict";
import { test } from "node:test";
import { meshtasticLine } from "../web/mesht.js";

// The shape firmware/main/net.c writes
const status = (o) => ({ listening: true, visits: 3, listened_s: 90, packets: 0, relayed_copies: 0, damaged: 0,
                         nodes_remembered: 0, nodes_last_hour: 0, in_range_last_hour: 0, best_rssi: 0,
                         last_heard_s: -1, ...o });

test("hidden when the box isn't listening, or there's no box", () => {
  assert.equal(meshtasticLine(undefined), null);
  assert.equal(meshtasticLine(null), null);
  assert.equal(meshtasticLine("nope"), null);
  assert.equal(meshtasticLine(status({ listening: false, nodes_last_hour: 4 })), null);
});

test("counts radios heard in the last hour, and how many are in reach", () => {
  assert.deepEqual(meshtasticLine(status({ nodes_last_hour: 5, in_range_last_hour: 2, last_heard_s: 30 })), {
    count: "5",
    text: "5 Meshtastic radios heard in the last hour, 2 in reach of this booth, the rest through relays. " +
          "They're on a different kind of mesh, so they can't get messages from this booth.",
  });
  assert.match(meshtasticLine(status({ nodes_last_hour: 1, in_range_last_hour: 1 })).text,
               /^1 Meshtastic radio heard in the last hour, in reach of this booth\. /);
  assert.match(meshtasticLine(status({ nodes_last_hour: 3, in_range_last_hour: 3 })).text, /, all in reach of this booth\. /);
  assert.match(meshtasticLine(status({ nodes_last_hour: 2, in_range_last_hour: 0 })).text, /, all through relays\. /);
});

test("says when the last one was, once the hour is up", () => {
  const at = (s) => meshtasticLine(status({ last_heard_s: s })).text;
  assert.equal(at(4000), "No Meshtastic radios heard in the last hour; the last one was an hour ago.");
  assert.match(at(3 * 3600), /the last one was 3 hours ago\.$/);
  assert.match(at(5 * 86400), /the last one was 5 days ago\.$/);
  assert.equal(meshtasticLine(status({ last_heard_s: 4000 })).count, "");
});

test("before anything is heard", () => {
  assert.equal(meshtasticLine(status({})).text, "This booth listens for Meshtastic radios too. None heard so far.");
  assert.match(meshtasticLine(status({ visits: 0 })).text, /will show here how many it hears\.$/);
});

test("odd numbers from the box don't make odd sentences", () => {
  // more in reach than heard can't happen; negative or missing counts read as none
  assert.match(meshtasticLine(status({ nodes_last_hour: 2, in_range_last_hour: 9 })).text, /, all in reach of this booth\. /);
  assert.equal(meshtasticLine(status({ nodes_last_hour: -1, visits: "x" })).text,
               "This booth listens for Meshtastic radios too, and will show here how many it hears.");
});
