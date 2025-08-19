# controller_game.py
# Autoplays Level-1: visit all 4 corners, count collisions, print a report.

import asyncio, json, random, websockets

WS_URL = "ws://127.0.0.1:55002"   # <— change if your server uses another port
CORNERS = [                      # must match the cyan flags in index.html
    {"x":  45, "y": 0, "z":  45},   # NE
    {"x": -45, "y": 0, "z":  45},   # NW
    {"x": -45, "y": 0, "z": -45},   # SW
    {"x":  45, "y": 0, "z": -45},   # SE
]

# -------- simple helpers --------
async def send(ws, **payload):
    await ws.send(json.dumps(payload))

async def move_to(ws, x, z, y=0):
    await send(ws, command="move", target={"x": x, "y": y, "z": z})

async def move_rel(ws, turn_deg, dist):
    await send(ws, command="move_relative", turn=float(turn_deg), distance=float(dist))

async def reset_sim(ws):
    await send(ws, command="reset")

# Very small avoidance maneuver when we collide
async def avoid(ws):
    # Step back a bit, random sidestep, and try again
    await move_rel(ws, 180, 2.5)                        # back up
    await asyncio.sleep(0.1)
    await move_rel(ws, random.choice([-60, 60]), 3.0)   # side step
    await asyncio.sleep(0.1)

# Wait for either a corner goal or a collision, with small timeouts so we can keep re-checking
async def wait_for_corner_or_collision(ws, target_idx):
    while True:
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
        except asyncio.TimeoutError:
            # loop again, keep waiting
            continue

        try:
            msg = json.loads(raw)
        except Exception:
            continue

        t = msg.get("type")
        if t == "goal_reached":
            # which: 'corner' | 'set_goal'
            if msg.get("which") == "corner":
                # if index is provided, we can check; otherwise accept any corner
                idx = msg.get("index")
                if idx is None or idx == target_idx:
                    return "reached"
        elif t == "collision":
            return "collision"
        # ignore confirmations/notes/etc.

async def play_episode(ws):
    # reset and give it a moment
    await reset_sim(ws)
    await asyncio.sleep(0.2)

    total_collisions = 0
    print("\n▶ starting episode")

    for i, c in enumerate(CORNERS):
        print(f"  → heading to corner {i+1} at ({c['x']}, {c['z']})")
        await move_to(ws, c["x"], c["z"])

        while True:
            outcome = await wait_for_corner_or_collision(ws, i)
            if outcome == "reached":
                print(f"    ✓ corner {i+1} reached")
                break
            elif outcome == "collision":
                total_collisions += 1
                print(f"    ✗ collision! total={total_collisions} → avoiding…")
                await avoid(ws)
                # re-issue the goal after avoid
                await move_to(ws, c["x"], c["z"])

    print(f"■ episode done — collisions: {total_collisions}\n")
    return total_collisions

async def main():
    async with websockets.connect(WS_URL) as ws:
        print("[ws] connected — game on!")
        episodes = 3    # run a few to get a stable average
        scores = []
        for e in range(1, episodes+1):
            print(f"=== EPISODE {e}/{episodes} ===")
            c = await play_episode(ws)
            scores.append(c)

        avg = sum(scores)/len(scores)
        print("=== SUMMARY ===")
        for i, s in enumerate(scores, 1):
            print(f"episode {i}: {s} collisions")
        print(f"average collisions: {avg:.2f}")

if __name__ == "__main__":
    asyncio.run(main())
