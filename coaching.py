"""Modèle de coaching : cycles, Long-Term Goal, Macro Goals, Micro Goals.

Source de vérité unique de la roadmap (partagée entre le dashboard, le
Check-in Agent et le Form Builder), persistée dans goals.json sous la clé
"coaching". Les cycles précédents sont archivés, jamais supprimés.

Structure :
    coaching = {
        "active": bool,
        "active_cycle_id": str | None,
        "cycles": [cycle, ...]
    }
    cycle = {
        "id": str,
        "start_date": "dd-mm-yyyy",
        "end_date": str | None,       # renseigné à l'archivage
        "archived_at": str | None,
        "phase": "off-season" | "improvement" | "contest-prep" | "post-show",
        "long_term_goal": {"title": str, "description": str, "target_date": str},
        "strategy": str,
        "macro_goals": [goal, ...],
        "micro_goals": [goal, ...],
    }
    goal = {
        "id": str,
        "type": "macro" | "micro",
        "parent_id": str | None,      # pour un micro goal : id du macro parent
        "title": str,
        "description": str,
        "status": "upcoming" | "in_progress" | "completed" | "blocked" | "cancelled",
        "start_date": str,
        "due_date": str,
        "completed_at": str | None,
        "priority": int,              # 1 = haute
        "order": int,
        "targets": [str],             # liens optionnels vers des targets mesurables
    }

La progression d'un Macro Goal est calculée depuis ses Micro Goals enfants
(jamais stockée) : pct = completed / total.
"""

import json
import os
from datetime import date
from uuid import uuid4

GOALS_PATH = "goals.json"

GOAL_STATUSES = ["upcoming", "in_progress", "completed", "blocked", "cancelled"]
PHASES = ["off-season", "improvement", "contest-prep", "post-show"]

_EMPTY_COACHING = {"active": False, "active_cycle_id": None, "cycles": []}


def _load_goals_file() -> dict:
    if not os.path.exists(GOALS_PATH):
        return {}
    with open(GOALS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_goals_file(content: dict) -> None:
    with open(GOALS_PATH, "w", encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=True, indent=4)


def load_coaching() -> dict:
    content = _load_goals_file()
    coaching = content.get("coaching", {})
    merged = dict(_EMPTY_COACHING)
    merged.update({k: v for k, v in coaching.items() if k in _EMPTY_COACHING})
    return merged


def _save_coaching(coaching: dict) -> None:
    content = _load_goals_file()
    content["coaching"] = coaching
    _save_goals_file(content)


def active_cycle() -> dict | None:
    coaching = load_coaching()
    if not coaching["active"] or not coaching["active_cycle_id"]:
        return None
    for cycle in coaching["cycles"]:
        if cycle["id"] == coaching["active_cycle_id"]:
            return cycle
    return None


def has_active_roadmap() -> bool:
    cycle = active_cycle()
    return bool(cycle and (cycle.get("macro_goals") or cycle.get("micro_goals")
                           or (cycle.get("long_term_goal") or {}).get("title")))


def goals_initialized() -> bool:
    return has_active_roadmap()


def _goal(goal_type: str, title: str, parent_id: str | None, description: str,
          due_date: str, priority: int, order: int) -> dict:
    return {
        "id": str(uuid4()).split("-")[0],
        "type": goal_type,
        "parent_id": parent_id,
        "title": title,
        "description": description,
        "status": "upcoming",
        "start_date": "",
        "due_date": due_date,
        "completed_at": None,
        "priority": int(priority or 1),
        "order": int(order or 0),
        "targets": [],
    }


def start_cycle(long_term_goal: dict, strategy: str, phase: str,
                macro_goals: list[dict], micro_goals: list[dict]) -> dict:
    """Archive le cycle actif, crée un nouveau cycle et l'active."""
    coaching = load_coaching()
    for cycle in coaching["cycles"]:
        if cycle.get("archived_at") is None:
            cycle["archived_at"] = date.today().strftime("%d-%m-%Y")
            cycle["end_date"] = date.today().strftime("%d-%m-%Y")
    macros = [_goal("macro", g.get("title", ""), None,
                    g.get("description", ""), g.get("due_date", ""),
                    g.get("priority", 1), i)
              for i, g in enumerate(macro_goals)]
    micros = []
    for i, g in enumerate(micro_goals):
        parent_id = None
        parent_title = str(g.get("parent_title", "") or g.get("macro_goal", "") or "").strip()
        if parent_title:
            for m in macros:
                if m["title"].strip().lower() == parent_title.lower():
                    parent_id = m["id"]
                    break
        micros.append(_goal("micro", g.get("title", ""), parent_id,
                            g.get("description", ""), g.get("due_date", ""),
                            g.get("priority", 2), i))
    cycle = {
        "id": str(uuid4()).split("-")[0],
        "start_date": date.today().strftime("%d-%m-%Y"),
        "end_date": None,
        "archived_at": None,
        "phase": phase if phase in PHASES else "off-season",
        "long_term_goal": {
            "title": (long_term_goal or {}).get("title", ""),
            "description": (long_term_goal or {}).get("description", ""),
            "target_date": (long_term_goal or {}).get("target_date", ""),
        },
        "strategy": strategy or "",
        "macro_goals": macros,
        "micro_goals": micros,
    }
    coaching["cycles"].append(cycle)
    coaching["active"] = True
    coaching["active_cycle_id"] = cycle["id"]
    _save_coaching(coaching)
    return cycle


def archive_active_cycle() -> bool:
    """Full Reset : archive le cycle actif, conserve tout l'historique."""
    coaching = load_coaching()
    changed = False
    for cycle in coaching["cycles"]:
        if cycle.get("archived_at") is None:
            cycle["archived_at"] = date.today().strftime("%d-%m-%Y")
            cycle["end_date"] = date.today().strftime("%d-%m-%Y")
            changed = True
    coaching["active"] = False
    coaching["active_cycle_id"] = None
    if changed or coaching["active"]:
        _save_coaching(coaching)
    return True


def macro_progress(macro: dict, micros: list[dict]) -> dict:
    """Progression calculée depuis les micros enfants (jamais stockée)."""
    children = [m for m in micros if m.get("parent_id") == macro["id"]]
    done = sum(1 for m in children if m["status"] == "completed")
    return {
        "done": done,
        "total": len(children),
        "pct": round(done * 100 / len(children)) if children else 0,
    }


def load_roadmap_view() -> dict:
    """Vue complète de la roadmap active pour le dashboard et l'API."""
    cycle = active_cycle()
    if cycle is None:
        return {"active": False, "long_term_goal": None, "strategy": "",
                "cycle": None, "macro_goals": [], "micro_goals": []}
    macros = []
    for m in cycle["macro_goals"]:
        item = dict(m)
        item["progress"] = macro_progress(m, cycle["micro_goals"])
        macros.append(item)
    return {
        "active": True,
        "long_term_goal": cycle["long_term_goal"],
        "strategy": cycle["strategy"],
        "phase": cycle["phase"],
        "cycle": {"id": cycle["id"], "start_date": cycle["start_date"]},
        "macro_goals": macros,
        "micro_goals": cycle["micro_goals"],
    }


def set_goal_status(goal_id: str, status: str) -> bool:
    """Met à jour le statut d'un goal du cycle actif (depuis le dashboard
    ou l'agent). Un macro n'est jamais auto-complété : seule une demande
    explicite (agent ou utilisateur) le clôture."""
    if status not in GOAL_STATUSES:
        raise ValueError(f"invalid goal status: {status}")
    coaching = load_coaching()
    if not coaching["active"] or not coaching["active_cycle_id"]:
        return False
    cycle = next((c for c in coaching["cycles"]
                  if c["id"] == coaching["active_cycle_id"]), None)
    if cycle is None:
        return False
    for goal in cycle["macro_goals"] + cycle["micro_goals"]:
        if goal["id"] == goal_id:
            goal["status"] = status
            goal["completed_at"] = (date.today().strftime("%d-%m-%Y")
                                    if status == "completed" else None)
            _save_coaching(coaching)
            return True
    return False


def update_roadmap_titles(long_term=None, macro=None, micro=None) -> dict:
    """Bridge pour l'ancien tool update_roadmap : remplace les listes de
    titres du cycle actif (statuts et ids conservés autant que possible)."""
    coaching = load_coaching()
    if not coaching["active"] or not coaching["active_cycle_id"]:
        raise ValueError("no active coaching cycle: start the initialization first")
    cycle = next((c for c in coaching["cycles"]
                  if c["id"] == coaching["active_cycle_id"]), None)
    if cycle is None:
        raise ValueError("no active coaching cycle: start the initialization first")
    if long_term is not None:
        cycle["long_term_goal"]["title"] = str(long_term[0]) if long_term else ""
    if macro is not None:
        new_macros = []
        for i, title in enumerate(macro):
            old = cycle["macro_goals"][i] if i < len(cycle["macro_goals"]) else None
            g = dict(old) if old else _goal("macro", "", None, "", "", 1, i)
            g["title"] = str(title)
            new_macros.append(g)
        cycle["macro_goals"] = new_macros
        # détache les micros orphelins
        ids = {m["id"] for m in new_macros}
        for g in cycle["micro_goals"]:
            if g.get("parent_id") not in ids:
                g["parent_id"] = None
    if micro is not None:
        new_micros = []
        for i, title in enumerate(micro):
            old = cycle["micro_goals"][i] if i < len(cycle["micro_goals"]) else None
            g = dict(old) if old else _goal("micro", "", None, "", "", 2, i)
            g["title"] = str(title)
            new_micros.append(g)
        cycle["micro_goals"] = new_micros
    _save_coaching(coaching)
    return {"long_term_goals": [cycle["long_term_goal"]["title"]],
            "macro_goals": [m["title"] for m in cycle["macro_goals"]],
            "micro_goals": [m["title"] for m in cycle["micro_goals"]]}


##################################
#Testing
##################################

if __name__ == "__main__":
    c = start_cycle(
        long_term_goal={"title": "Compétition Classic Physique 2027",
                        "description": "Monter sur scène", "target_date": "01-09-2027"},
        strategy="Off-season 9 mois puis prep 12 semaines.",
        phase="off-season",
        macro_goals=[{"title": "Développer le haut du corps", "description": "",
                      "due_date": "01-04-2027", "priority": 1}],
        micro_goals=[{"parent_title": "Développer le haut du corps",
                      "title": "Split chest 2x/semaine", "description": "",
                      "due_date": "15-01-2027", "priority": 1}],
    )
    view = load_roadmap_view()
    print(json.dumps(view, ensure_ascii=False, indent=2)[:1500])
    mid = view["micro_goals"][0]["id"]
    set_goal_status(mid, "completed")
    print("progress:", load_roadmap_view()["macro_goals"][0]["progress"])
    archive_active_cycle()
    print("après archive, active:", load_roadmap_view()["active"])
