#!/usr/bin/env python3
"""End-to-end standalone Go server smoke test (Stage 4: ZERO Legible process)."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent.parent
GO_BIN = REPO / "build" / "go_server" / "win-amd64" / "tftf_server.exe"


def wait_port(port: int, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"Port {port} did not open within {timeout}s")


def call(port: int, method: str, path: str, body: dict | None = None) -> tuple[dict, float]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw), (time.perf_counter() - t0) * 1000


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tftf_s4_") as tmp:
        port = 18480
        env = os.environ.copy()
        env.update({
            "HTTP_PORT": str(port),
            "LEGIBLE_BIND": "127.0.0.1",
            "TFTF_LOG_DIR": tmp,
            "TFTF_EDITION": "progression",
        })
        proc = subprocess.Popen([str(GO_BIN)], cwd=str(REPO), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_port(port)

            def check(name: str, method: str, path: str, body=None, pred=None):
                res, ms = call(port, method, path, body)
                if pred:
                    assert pred(res), f"Assertion failed on {name}: {str(res)[:300]}"
                print(f"[OK] {name:44s} {ms:5.1f}ms")
                return res

            check("GET /_go/health", "GET", "/_go/health", pred=lambda r: r["stage"] == "stage-4-standalone" and r["standalone"] is True and r["proxy_enabled"] is False)
            check("POST /auth/login", "POST", "/auth/login", {"credentials": {"udid": "test-udid-1"}}, pred=lambda r: r["result"]["stoken"].startswith("offline-") and r["result"]["user"]["name"])
            check("GET /account/data?cl=822754", "GET", "/account/data?cl=822754", pred=lambda r: "gold" in r["result"]["res"] and "sc" in r["result"]["res"] and r["result"]["chatEnabled"] is True)
            check("GET /tutorial/get-login-data", "GET", "/tutorial/get-login-data", pred=lambda r: r["result"]["FTE"]["s"] == 2)
            check("POST /bcg/getBaseHeroData", "POST", "/bcg/getBaseHeroData", {"heroes": [{"bid": "optimusprime_cin_tf", "rank": 2, "level": 15}]}, pred=lambda r: len(r["result"]) == 1 and r["result"][0]["max_hp"] > 0)
            check("POST /bcg/setSavedTeam", "POST", "/bcg/setSavedTeam", {"teamID": "0", "heroes": ["optimusprime_cin_tf"]}, pred=lambda r: len(r["result"]["updates"]["savedTeams"]) == 1)
            check("GET /autorefresh/events/refresh", "GET", "/autorefresh/events/refresh", pred=lambda r: r["error"] is None)
            check("GET /autorefresh/grouprefresh", "GET", "/autorefresh/grouprefresh?groups.0.name=missionsconfig&groups.1.name=gamestore&groups.2.name=raid&groups.3.name=gacha&groups.4.name=ave", pred=lambda r: len(r["result"]["updates"]) == 5)
            base_res = check(
                "GET /base/active (per-slot 10x gold)",
                "GET",
                "/base/active",
                pred=lambda r: (
                    "userBase" in r["result"]
                    and len(r["async"][0]["payload"]) >= 7
                    and any(p.get("resource") == "gold_22_33" for p in r["async"][0]["payload"])
                ),
            )
            claim_slot = next(
                (p["resource"] for p in base_res["async"][0]["payload"] if p.get("resource", "").startswith("gold_") and p.get("balance", 0) > 0),
                "gold_22_33",
            )
            check(
                f"POST /base/claim ({claim_slot})",
                "POST",
                f"/base/claim/users/user_base_1/generator/{claim_slot}",
                {},
                pred=lambda r: r.get("error") is None and (
                    (len(r["result"].get("redeemers", [])) > 0 and r["result"]["redeemers"][0]["a"] == "redeem" and r["result"]["redeemers"][0]["q"] > 0)
                    or r["result"].get("redeemers") == []
                ),
            )

            # Story quest full loop (baked legacy 2.4.1 + compiled story 3.1.1)
            check("POST /quests/quest-begin/2.4.1", "POST", "/quests/quest-begin/2.4.1", {"tm0": "optimusprime_cin_tf"}, pred=lambda r: "2.4.1" in r["result"]["activeQuests"] and "map" in r["result"]["activeQuests"]["2.4.1"])
            check("POST /quests/quest-begin/3.1.1", "POST", "/quests/quest-begin/3.1.1", {"tm0": "optimusprime_cin_tf"}, pred=lambda r: "3.1.1" in r["result"]["activeQuests"] and "map" in r["result"]["activeQuests"]["3.1.1"])
            check("POST /quests/quest-movedir/3.1.1-0/1/-1", "POST", "/quests/quest-movedir/3.1.1-0/1/-1", {}, pred=lambda r: len(r["result"]["results"]) >= 1)
            check("POST /matches/resolve-match/quests_fight", "POST", "/matches/resolve-match/quests_fight", {
                "qid": "3.1.1-0", "id": "b1", "results": {"result": "WON"},
                "game_stats": {"player_0_stats": {"char": "optimusprime_cin_tf", "hp_percent": 0.9}, "player_1_stats": {"hp_percent": 0.0}},
            }, pred=lambda r: any(a["component"] == "QuestsManager" for a in r["async"]) and any(a["component"] == "ResourcesManager" for a in r["async"]))

            # Alliance / AvE / Chat / PvP / Canned fallback
            check("GET /alliances/refresh", "GET", "/alliances/refresh", pred=lambda r: r["result"]["alliance"]["tag"] == "OFF")
            check("POST /tftf/alliance/sync", "POST", "/tftf/alliance/sync", {"uid": "12345"}, pred=lambda r: r["result"]["ok"] is True)
            check("POST /tftf/ave/sync", "POST", "/tftf/ave/sync", {"uid": "12345"}, pred=lambda r: r["result"]["ok"] is True)
            check("GET /chat/data", "GET", "/chat/data", pred=lambda r: r["result"]["chatEnabled"] is True)
            check("POST /matches/activate-match/pvp_fight", "POST", "/matches/activate-match/pvp_fight", {}, pred=lambda r: "matchAttributes" in r["result"])
            check("GET /unmapped/canned/fallback", "GET", "/unmapped/canned/fallback", pred=lambda r: r == {"error": None, "result": {}})

            print("\nStage 4 standalone Go server: ALL 19 CHECKS PASSED (ZERO Legible)!")
            return 0
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
