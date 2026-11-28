#!/usr/bin/env python3
"""
Per-cat curfew for a SureFlap Microchip Cat Flap Connect.

The Sure Petcare app's curfew applies to every cat. This script changes ONE
cat's own permission instead:
  - between OUT_FROM and IN_FROM (London time) -> "allowed outside"
  - otherwise                                 -> "indoor only" (can still come IN)

It works out the right state from the current time, so it is safe to run
as often as you like (late or repeated runs just re-apply the same state).

Env vars:
  SURE_EMAIL, SURE_PASSWORD   your Sure Petcare login (required)
  PET_NAME                    default "Clem"
  OUT_FROM / IN_FROM          default "08:00" / "21:30"
  TIMEZONE                    default "Europe/London"

Usage:
  python clem_curfew.py          apply the right state now
  python clem_curfew.py --list   show your devices and pets, change nothing
  python clem_curfew.py --dry-run
"""
import json
import os
import random
import sys
import urllib.request
from datetime import datetime, time
from zoneinfo import ZoneInfo

API = "https://app.api.surehub.io/api"
PROFILE_OUTDOOR = 2
PROFILE_INDOOR_ONLY = 3
CAT_FLAP = 6  # Microchip Cat Flap Connect (the Pet Door Connect has no per-pet modes)

DEVICE_ID = os.environ.get("SURE_DEVICE_ID") or str(random.randint(10**9, 10**10 - 1))


def call(method, path, token=None, body=None):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Origin": "https://surepetcare.io",
        "Referer": "https://surepetcare.io",
        "X-Requested-With": "com.sureflap.surepetcare",
        "X-Device-Id": DEVICE_ID,
        "User-Agent": "clem-curfew/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def simple(name):
    """Lowercase letters/digits only, so 'clem 🤎' matches 'Clem'."""
    return "".join(c for c in (name or "").lower() if c.isalnum())


def parse(hhmm):
    h, m = hhmm.split(":")
    return time(int(h), int(m))


def main():
    args = set(sys.argv[1:])
    pet_name = os.environ.get("PET_NAME", "Clem")
    out_from = parse(os.environ.get("OUT_FROM", "08:00"))
    in_from = parse(os.environ.get("IN_FROM", "21:30"))
    tz = ZoneInfo(os.environ.get("TIMEZONE", "Europe/London"))

    login = call("POST", "/auth/login", body={
        "email_address": os.environ["SURE_EMAIL"],
        "password": os.environ["SURE_PASSWORD"],
        "device_id": DEVICE_ID,
    })
    token = login["data"]["token"]

    start = call("GET", "/me/start", token)["data"]
    devices, pets = start.get("devices", []), start.get("pets", [])

    if "--list" in args:
        for d in devices:
            print(f"device  id={d['id']:<8} type={d.get('product_id')}  {d.get('name')}")
        for p in pets:
            print(f"pet     id={p['id']:<8} tag={p.get('tag_id')}  {p.get('name')}")
        return

    pet = next((p for p in pets if simple(p.get("name")) == simple(pet_name)), None)
    if not pet:
        sys.exit(f"No pet called {pet_name!r}. Found: {[p.get('name') for p in pets]}")

    flaps = [d for d in devices if d.get("product_id") == CAT_FLAP]
    if not flaps:
        sys.exit("No Microchip Cat Flap Connect found (per-cat permissions need that model).")

    now = datetime.now(tz)
    allowed_out = out_from <= now.time() < in_from
    profile = PROFILE_OUTDOOR if allowed_out else PROFILE_INDOOR_ONLY
    label = "allowed outside" if allowed_out else "indoor only"
    print(f"{now:%Y-%m-%d %H:%M %Z}: {pet['name']} -> {label}")

    if "--dry-run" in args:
        return
    for flap in flaps:
        call("PUT", f"/device/{flap['id']}/tag/{pet['tag_id']}", token, {"profile": profile})
        print(f"  set on {flap.get('name')}")


if __name__ == "__main__":
    main()
