"""Breed express rapide (sans règle de sexe) : étoile lue sur la carte, puis pages Stats seulement.   python tests/test_fast_iv.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _mocks  # noqa: F401,E402
from unittest import mock  # noqa: E402

from eggbot import ivcheck, session, targets  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("OK    " if ok else "ECHEC ") + name + (" " + str(detail) if detail else ""))
    if not ok:
        FAILS.append(name)


def run_iv(stats_only):
    keys = []
    pats = [mock.patch.object(ivcheck, "_press", lambda k, *a, **kw: keys.append(k)),
            mock.patch.object(ivcheck, "_open_summary", lambda: keys.append("OPEN")),
            mock.patch.object(ivcheck, "_grab", lambda: None),
            mock.patch.object(ivcheck.shiny, "read_page", lambda rgb: {"on_page": True, "shiny": False}),
            mock.patch.object(ivcheck, "read_gender", lambda rgb: "F"),
            mock.patch.object(ivcheck, "_read_with_retry", lambda: {"on_page": True, "perfect": 1, "values": [31, 1, 2, 3, 4, 5]}),
            mock.patch.object(ivcheck, "ui_set", lambda **k: None), mock.patch.object(ivcheck, "_push", lambda *a, **k: None),
            mock.patch.object(ivcheck, "log", lambda *a: None), mock.patch.object(ivcheck, "check_stop", lambda: None)]
    for p in pats:
        p.start()
    try:
        res = ivcheck.run_after_batch(5, force=True, close=False, stats_only=stats_only)
    finally:
        for p in pats:
            p.stop()
    return keys, res


k_full, r_full = run_iv(False)
k_fast, r_fast = run_iv(True)
check("contrôle complet : Gauche/Droite pour chaque Pokémon", k_full.count(ivcheck.IV_BACK_KEY) == 4, k_full)
check("contrôle rapide : jamais de Gauche (pas de 1re page)", ivcheck.IV_BACK_KEY not in k_fast, k_fast)
check("contrôle rapide : OPEN, Droite une fois, puis Bas x4", k_fast == ["OPEN", ivcheck.IV_STATS_KEY] + [ivcheck.IV_NEXT_KEY] * 4, k_fast)
check("contrôle rapide : 5 IV lus, aucune erreur", len(r_fast["results"]) == 5 and not r_fast["error"], r_fast["error"])
print(f"      touches : complet {len(k_full)}, rapide {len(k_fast)}")

with mock.patch.object(targets, "get_rules", lambda: []):
    check("aucune règle -> sexe inutile", not targets.needs_gender())
with mock.patch.object(targets, "get_rules", lambda: [{"sex": "*", "n": 5, "req": []}]):
    check("règle « peu importe » -> sexe inutile", not targets.needs_gender())
with mock.patch.object(targets, "get_rules", lambda: [{"sex": "F", "n": 5, "req": []}]):
    check("règle femelle -> sexe lu (contrôle complet)", targets.needs_gender())


# ---- boucle express : HUD lu, mode rapide choisi, shiny vu sur la carte -> arrêt sans reset
def run_loop(hud, rules=()):
    calls = {"stats_only": None, "reset": 0}

    def fake_iv(count, **kw):
        calls["stats_only"] = kw.get("stats_only")
        return {"results": [1] * 5, "values": [[0] * 6] * 5, "genders": [None] * 5, "jackpots": [], "shinies": [], "error": None}

    def fake_reset():
        calls["reset"] += 1
        raise SystemExit("reset")
    pats = [mock.patch.object(session, "_run_batch", lambda lot: None), mock.patch.object(session, "_check_egg_at_start", lambda: None),
            mock.patch.object(session, "_reset_game", fake_reset), mock.patch.object(session, "ui_set", lambda **k: None),
            mock.patch.object(session, "notify", lambda *_: None), mock.patch.object(session, "bump", lambda *a, **k: None),
            mock.patch.object(session, "FETCH_EGG_AT_START", False), mock.patch.object(session.time, "sleep", lambda *_: None),
            mock.patch.object(session.hudshiny, "check", lambda *a, **k: hud), mock.patch.object(session.ivcheck, "run_after_batch", fake_iv),
            mock.patch.object(session, "_express_close_menus", lambda: None), mock.patch.object(session, "_express_limit", lambda: None),
            mock.patch.object(targets, "get_rules", lambda: list(rules))]
    for p in pats:
        p.start()
    msg = "fini sans exception"
    try:
        session._express_loop(False, 5, 0, 0)
    except SystemExit as e:
        msg = str(e)
    finally:
        for p in pats:
            p.stop()
    return calls, msg


ok_hud = {"shinies": [], "slots": 6, "error": None}
c, m = run_loop(ok_hud)
check("express sans règle de sexe : contrôle rapide puis reset", c["stats_only"] is True and c["reset"] == 1, (c, m))
c, m = run_loop({"shinies": [3], "slots": 6, "error": None})
check("express : étoile sur la carte -> SHINY trouvé, PAS de reset", c["reset"] == 0 and m == "fini sans exception", (c, m))
c, m = run_loop({"shinies": [], "slots": 0, "error": "HUD introuvable"})
check("express : équipe illisible -> contrôle complet (étoile page par page)", c["stats_only"] is False and c["reset"] == 1, (c, m))
c, m = run_loop(ok_hud, rules=[{"sex": "M", "n": 5, "req": []}])
check("express avec règle mâle -> contrôle complet", c["stats_only"] is False, (c, m))

print()
print("TOUT EST OK" if not FAILS else f"{len(FAILS)} ECHEC(S) : {FAILS}")
sys.exit(1 if FAILS else 0)
