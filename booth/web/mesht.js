// mesht.js - what the booth tells visitors about Meshtastic radios nearby.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// The box's radio visits a Meshtastic channel now and then, listen-only, and
// counts the radios it hears there (firmware/README.md, "Noticing Meshtastic").
// It reports them in the "meshtastic" section of /status. This turns that into
// one line for the home screen. Meshtastic doesn't speak Reticulum, so the
// line says plainly that these people can't be messaged from the booth.

// How long ago, from seconds.
function agoS(s) {
  if (s < 90) return "a minute ago";
  if (s < 3600) return `${Math.round(s / 60)} minutes ago`;
  const h = Math.round(s / 3600);
  if (h < 48) return h === 1 ? "an hour ago" : `${h} hours ago`;
  return `${Math.round(h / 24)} days ago`;
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const whole = (v) => (Number.isFinite(v) && v >= 0 ? Math.floor(v) : null);

// The /status body's "meshtastic" section -> {count, text}, or null when the box
// isn't listening (or isn't a box at all: the dev bridge has no /status).
export function meshtasticLine(m) {
  if (!m || typeof m !== "object" || m.listening !== true) return null;
  const n = whole(m.nodes_last_hour) ?? 0;
  const near = Math.min(whole(m.in_range_last_hour) ?? 0, n);
  const visits = whole(m.visits) ?? 0;
  const last = Number.isFinite(m.last_heard_s) ? m.last_heard_s : -1;
  const apart = "They're on a different kind of mesh, so they can't get messages from this booth.";
  if (n > 0) {
    const reach = near === n ? (n === 1 ? "in reach of this booth" : "all in reach of this booth")
      : near > 0 ? `${near} in reach of this booth, the rest through relays`
      : "all through relays";
    return { count: String(n), text: `${plural(n, "Meshtastic radio", "Meshtastic radios")} heard in the last hour, ${reach}. ${apart}` };
  }
  if (last >= 0) return { count: "", text: `No Meshtastic radios heard in the last hour; the last one was ${agoS(last)}.` };
  if (visits > 0) return { count: "", text: "This booth listens for Meshtastic radios too. None heard so far." };
  return { count: "", text: "This booth listens for Meshtastic radios too, and will show here how many it hears." };
}
