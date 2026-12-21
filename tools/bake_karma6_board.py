import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

"""
Rebuild Server/data/stories_compiled/1.1.2.board.json (Six Paths of Cybertron / 六道轮回)
using the exact 6-class radial spoke layout from reverse-eng Server/gamedata.py,
with Solus Prime (solus_gs) added to the Tech spoke (240 deg) and clean arena maps.
"""

import json
import math
from pathlib import Path

ROOT = Path(r"e:\Agent\TFTF-upstream")
OUT_PATH = ROOT / "Server" / "data" / "stories_compiled" / "1.1.2.board.json"

CHALLENGE_DIM = 33
CHALLENGE_CENTER = (16, 16)
CHALLENGE_R = 14
SPOKE_ANGLES = [0, math.pi / 3, 2 * math.pi / 3, math.pi, 4 * math.pi / 3, 5 * math.pi / 3]
ARENAS = ["chicago", "hongkong", "rust"]

SPOKE_ENEMIES = [
    # 0: Brawler (East, 0 deg)
    [
        "sharkticon_gs_brawler",
        "sunstreaker_gs_deluxe2008",
        "swoop_gs_deluxe2008",
        "ironhide_gs_kabam",
        "hotlink_gs_leader2015",
        "thundercracker_gs_leader2015",
        "grindor_cin_rotf",
        "tantrum_gs_kabam",
        "bugbite_gs_kabam",
        "optimusprime_cin_tf",
        "optimusprimal_bw_mp32",
        "optimusprime_sg_voyager2015",
        "motormaster_gs_voyager2015",
        "wildrider_gs_deluxe2016",
        "grimlock_gs_mp08",
    ],
    # 1: Scout (NE, 60 deg)
    [
        "sharkticon_gs_scout",
        "barricade_cin_dotm",
        "kickback_gs_kabam",
        "slipstream_gs",
        "thrust_gs_deluxe2008",
        "prowl_gs_deluxe2016",
        "jazz_gs_twm05",
        "sideswipe_gs",
        "breakdown_gs",
        "bumblebee_gs_kabam",
        "windblade_gs",
        "cheetor_bw_transmetal",
    ],
    # 2: Warrior (NW, 120 deg)
    [
        "sharkticon_gs_warrior",
        "bonecrusher_cin_rotf",
        "dirge_gs_deluxe2008",
        "sunstorm_gs_leader2015",
        "hotrod_cin_tlk",
        "hound_cin_tlk",
        "chromia_gs_kabam",
        "arcee_gs_deluxe2014",
        "necrotronus_gs_kabam",
        "scorponok_bw_kabam",
        "bludgeon_gs_rd20",
        "sideswipe_cin_rotf",
        "drift_cin_aoe",
        "dragstrip_gs_deluxe2016",
    ],
    # 3: Tactician (West, 180 deg)
    [
        "sharkticon_gs_tactician",
        "dinobot_bw_kabam",
        "cyclonus_gs_uw06",
        "ionstorm_gs_leader2015",
        "bumblebee_cin_dotm",
        "ultramagnus_gs_leader",
        "rodimusprime_gs_mp09",
        "starsaber_gs_leader2014",
        "elita_one_gs",
        "nemesisprime_gs_voyager2015",
        "megatron_gs_leader2015",
        "soundblaster_gs_mp13b",
        "fte_stars_gs_t3",
        "fte_optimus_gs_t3",
    ],
    # 4: Tech (SW, 240 deg) — includes Solus Prime (solus_gs)
    [
        "sharkticon_gs_tech",
        "acidstorm_gs_leader2015",
        "bitstream_gs_leader2015",
        "wheeljack_gs_mp20",
        "ratchet_gs_kabam",
        "rhinox_gs_voyager2014",
        "mirage_gs_deluxe2016",
        "jetfire_gs_leader2014",
        "lifeline_gs_deluxe2014",
        "blaster_gs_leader2016",
        "skywarp_gs_leader2015",
        "soundwave_gs",
        "shockwave_gs",
        "solus_gs",
    ],
    # 5: Demolition (SE, 300 deg)
    [
        "sharkticon_gs_demolition",
        "ramjet_gs_deluxe2008",
        "mixmaster_cin_rotf",
        "cliffjumper_gs_kabam",
        "ironhide_cin_rotf",
        "deadend_gs_deluxe2015",
        "waspinator_gs_deluxe",
        "ultramagnus_sg_leader",
        "megatronus_gs_kabam",
        "novastorm_gs_leader2015",
        "megatron_cin_rotf",
        "galvatron_gs_voyager2016",
    ],
]


def _get_spoke_ray(cx, cy, angle, num_steps):
    dx, dy = math.cos(angle), math.sin(angle)
    path = [(cx, cy)]
    for _ in range(num_steps):
        px, py = path[-1]
        best_cand = None
        best_dist = 1e9
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                if ox == 0 and oy == 0:
                    continue
                nx, ny = px + ox, py + oy
                if (nx, ny) in path:
                    continue
                if not (0 <= nx < CHALLENGE_DIM and 0 <= ny < CHALLENGE_DIM):
                    continue
                proj = (nx - cx) * dx + (ny - cy) * dy
                cur_proj = (px - cx) * dx + (py - cy) * dy
                if proj <= cur_proj + 0.25:
                    continue
                perp = abs((nx - cx) * dy - (ny - cy) * dx)
                score = perp * 2.5 - (proj - cur_proj) * 0.4
                if score < best_dist:
                    best_dist = score
                    best_cand = (nx, ny)
        if best_cand is None:
            break
        path.append(best_cand)
    return path


def _get_outer_ring(cx, cy, r):
    pts = []
    seen = set()
    for deg in range(0, 360, 2):
        rad = math.radians(deg)
        x = int(round(cx + r * math.cos(rad)))
        y = int(round(cy + r * math.sin(rad)))
        if 0 <= x < CHALLENGE_DIM and 0 <= y < CHALLENGE_DIM and (x, y) not in seen:
            seen.add((x, y))
            pts.append((x, y))
    return pts


def build_board():
    cx, cy = CHALLENGE_CENTER
    grid = [[{"walkable": False, "hidden": True} for _ in range(CHALLENGE_DIM)] for _ in range(CHALLENGE_DIM)]
    adj = {}

    def add_link(a, b):
        if a == b:
            return
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)

    # 1. Outer ring
    ring = _get_outer_ring(cx, cy, CHALLENGE_R)
    for i in range(len(ring)):
        a = ring[i]
        b = ring[(i + 1) % len(ring)]
        add_link(a, b)
        grid[a[0]][a[1]] = {"walkable": True, "hidden": False, "lab": "Nexus Ring"}

    # 2. 6 class spokes
    total_enemies = 0
    for s_idx, (angle, bots) in enumerate(zip(SPOKE_ANGLES, SPOKE_ENEMIES)):
        ray = _get_spoke_ray(cx, cy, angle, len(bots))
        for i in range(len(ray) - 1):
            add_link(ray[i], ray[i + 1])

        # Connect tip to nearest outer ring tile
        tip = ray[-1]
        nearest_ring = min(ring, key=lambda p: (p[0] - tip[0]) ** 2 + (p[1] - tip[1]) ** 2)
        add_link(tip, nearest_ring)

        for step_i, bid in enumerate(bots, 1):
            if step_i >= len(ray):
                break
            tx, ty = ray[step_i]
            is_final = (step_i == len(bots))
            arena = ARENAS[(s_idx + step_i) % len(ARENAS)]
            tod = step_i % 3
            grid[tx][ty] = {
                "walkable": True,
                "hidden": False,
                "final": is_final,
                "lab": f"Trial: {bid}",
                "boss": bid,
                "entities": {
                    bid: {
                        "key": bid,
                        "character": bid,
                        "entityType": "boss",
                        "parentEntityType": "boss",
                        "isFinalBoss": is_final,
                        "characters": [bid],
                        "rank": 1,
                        "level": 61 if is_final else 36,
                        "sig_lvl": 100,
                        "flvl": 0,
                        "aiType": 0,
                        "aiString": "Hard" if is_final else "Hardish",
                        "aiPer": "Ranged",
                        "mapOverride": arena,
                        "todIndex": tod,
                    }
                },
            }
            total_enemies += 1

    # 3. Start tile at center
    grid[cx][cy] = {"walkable": True, "hidden": False, "start": True, "lab": "Start"}

    # 4. Write links & count walkables
    walkable_count = 0
    for x in range(CHALLENGE_DIM):
        for y in range(CHALLENGE_DIM):
            cell = grid[x][y]
            if cell.get("walkable"):
                walkable_count += 1
                nbs = sorted(adj.get((x, y), set()))
                links = [{"x": nx, "y": ny} for nx, ny in nbs]
                cell["links"] = links
                cell["visibleLinks"] = links

    return {
        "dim": CHALLENGE_DIM,
        "walkableCount": walkable_count,
        "grid": grid,
    }, total_enemies


def main():
    board, total_enemies = build_board()
    OUT_PATH.write_text(json.dumps(board, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Generated {OUT_PATH.name}: dim={board['dim']} walkable={board['walkableCount']} enemies={total_enemies} (6 class spokes, solus_gs in Tech)")


if __name__ == "__main__":
    main()
