import json, os

REGISTRY_PATH = os.environ.get("REGISTRY_PATH", "registry.json")

DEFAULT_CONFIG = {
    "activation_threshold": "09:00",
    "target_lag_pct": 50,
}

def _default():
    return {"admin_ids": [], "zsms": {}, "tsms": {}, "config": DEFAULT_CONFIG.copy()}

def load():
    if not os.path.exists(REGISTRY_PATH):
        d = _default(); save(d); return d
    with open(REGISTRY_PATH, encoding="utf-8") as f:
        d = json.load(f)
    for k, v in _default().items():
        d.setdefault(k, v)
    return d

def save(d):
    with open(REGISTRY_PATH, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)

def add_tsm(name, username, zsm=None):
    d = load()
    if name in d["tsms"]:
        return False, f"TSM '{name}' already exists."
    d["tsms"][name] = {"username": username, "chat_id": None, "zsm": zsm, "active": True}
    save(d); return True, f"✅ TSM '{name}' added (ZSM: {zsm or 'none'})."

def remove_tsm(name):
    d = load()
    if name not in d["tsms"]:
        return False, f"TSM '{name}' not found."
    del d["tsms"][name]
    save(d); return True, f"🗑 TSM '{name}' removed."

def mark_vacant(name):
    d = load()
    if name not in d["tsms"]:
        d["tsms"][name] = {"username": None, "chat_id": None, "zsm": None, "active": False}
    else:
        d["tsms"][name]["active"] = False
        d["tsms"][name]["chat_id"] = None
    save(d); return True, f"🕳 TSM '{name}' marked VACANT."

def add_zsm(name, username):
    d = load()
    if name in d["zsms"]:
        return False, f"ZSM '{name}' already exists."
    d["zsms"][name] = {"username": username, "chat_id": None, "active": True}
    save(d); return True, f"✅ ZSM '{name}' added."

def remove_zsm(name):
    d = load()
    if name not in d["zsms"]:
        return False, f"ZSM '{name}' not found."
    del d["zsms"][name]
    for t in d["tsms"].values():
        if t.get("zsm") == name: t["zsm"] = None
    save(d); return True, f"🗑 ZSM '{name}' removed & unmapped."

def map_tsm_zsm(tsm, zsm):
    d = load()
    if tsm not in d["tsms"]: return False, f"TSM '{tsm}' not found."
    if zsm not in d["zsms"]: return False, f"ZSM '{zsm}' not found."
    d["tsms"][tsm]["zsm"] = zsm
    save(d); return True, f"🔗 '{tsm}' mapped to '{zsm}'."

def link_user(username, chat_id):
    if not username: return []
    uname = username.lstrip("@").lower()
    d = load(); linked = []
    for n, t in d["tsms"].items():
        if (t.get("username") or "").lstrip("@").lower() == uname and not t.get("chat_id"):
            t["chat_id"] = chat_id; linked.append(f"TSM:{n}")
    for n, z in d["zsms"].items():
        if (z.get("username") or "").lstrip("@").lower() == uname and not z.get("chat_id"):
            z["chat_id"] = chat_id; linked.append(f"ZSM:{n}")
    if linked: save(d)
    return linked

def update_config(**kw):
    d = load(); d["config"].update(kw); save(d)
