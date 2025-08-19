# controller_ws.py
# WebSocket controller for your sim (ws://127.0.0.1:55001)
# - Sets a corner goal
# - Requests camera frames
# - Simple CV to avoid obstacles
# - Sends move_relative commands (turn, distance)

import asyncio, json, base64, random
import numpy as np
import cv2
import websockets

WS_URL = "ws://127.0.0.1:55002"

# ---------- CV helpers ----------
def image_to_obstacle_map(img_bgr: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    bw = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                               cv2.THRESH_BINARY_INV, 21, 7)
    bw = cv2.morphologyEx(bw, cv2.MORPH_OPEN, np.ones((3,3), np.uint8), iterations=1)
    return (bw > 0).astype(np.uint8)

def left_center_right_occupancy(obst: np.ndarray) -> tuple[float,float,float]:
    h, w = obst.shape
    roi = obst[int(2*h/3):, :]   # bottom third = what's ahead
    thirds = np.array_split(roi, 3, axis=1)
    occ = [t.mean() for t in thirds]   # 0..1, higher = more blocked
    return occ[0], occ[1], occ[2]

# ---------- Controller logic ----------
async def run():
    collisions = 0

    async with websockets.connect(WS_URL, max_size=None) as ws:
        print("[ws] connected")

        # Choose one corner goal (x,z near edges of 100x100 floor)
        corner = random.choice([(45,45), (-45,45), (45,-45), (-45,-45)])
        await ws.send(json.dumps({"command": "set_goal", "position": {"x": corner[0], "y": 0, "z": corner[1]}}))

        # Main loop
        for step in range(400):
            # Ask for a camera image
            await ws.send(json.dumps({"command": "capture_image"}))

            # Read messages until we get the capture response; also count collisions
            image_b64 = None
            while True:
                msg = json.loads(await ws.recv())
                mtype = msg.get("type")
                if mtype == "collision":
                    collisions += 1
                    print(f"[collision] count={collisions}")
                elif mtype == "capture_image_response":
                    image_b64 = msg.get("image")
                    break
                elif mtype in ("confirmation", "goal_reached"):
                    # optional logs
                    pass

            # Decode "data:image/png;base64,....."
            if image_b64.startswith("data:image"):
                image_b64 = image_b64.split(",", 1)[1]
            img_bytes = base64.b64decode(image_b64)
            img_arr = np.frombuffer(img_bytes, np.uint8)
            frame = cv2.imdecode(img_arr, cv2.IMREAD_COLOR)

            # Simple obstacle check
            obst = image_to_obstacle_map(frame)
            left, center, right = left_center_right_occupancy(obst)

            # Decide a move: avoid center obstacles
            turn_deg = 0
            dist = 2.5  # small step
            if center > 0.25:               # blocked ahead
                if left < right:
                    turn_deg = -25          # turn left
                else:
                    turn_deg = 25           # turn right
                dist = 1.8                  # smaller step when turning
            else:
                # slight bias toward freer side
                if left + 0.05 < right:     # freer on left
                    turn_deg = -10
                elif right + 0.05 < left:   # freer on right
                    turn_deg = 10

            cmd = {"command": "move_relative", "turn": turn_deg, "distance": dist}
            await ws.send(json.dumps(cmd))

            # tiny pause to let sim update
            await asyncio.sleep(0.05)

        print(f"[done] steps=400  collisions={collisions}")

if __name__ == "__main__":
    asyncio.run(run())
