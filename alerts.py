from datetime import time as _t

def cutoff_time(cfg):
    h, m = cfg["activation_threshold"].split(":")
    return _t(int(h), int(m))

def _fmt(t):
    return t.strftime("%I:%M %p").lstrip("0") if t else "inactive"

def _role(r):
    p = []
    if r["dp"]: p.append(f"DP {r['dp']}")
    if r["ao"]: p.append(f"AO {r['ao']}")
    return " / ".join(p) if p else "—"

def build_alerts(rows, reg, check_time):
    cfg = reg["config"]
    cut = cutoff_time(cfg)
    run_target = check_time is not None and check_time >= _t(11, 0)
    reg_tsms = reg["tsms"]
    by_tsm, vacant, unknown = {}, [], []

    for r in rows:
        name = r["tsm"]
        if name not in reg_tsms:
            unknown.append(r); continue
        if not reg_tsms[name].get("active", True):
            vacant.append(r); continue

        bucket = by_tsm.setdefault(name, {}).setdefault(r["distributor"], {"activation": [], "target_lag": []})
        if r["active_time"] is None or r["active_time"] > cut:
            bucket["activation"].append(r)
        if run_target and r["target"] and r["achievement"] is not None:
            if r["achievement"] < r["target"] * (cfg["target_lag_pct"] / 100.0):
                bucket["target_lag"].append(r)

    for t in list(by_tsm):
        for d in list(by_tsm[t]):
            b = by_tsm[t][d]
            if not b["activation"] and not b["target_lag"]:
                del by_tsm[t][d]
        if not by_tsm[t]: del by_tsm[t]
    return {"by_tsm": by_tsm, "vacant": vacant, "unknown": unknown}

def tsm_message(tsm, dist, data, cut):
    lines = [f"🚨 Hi {tsm}", "", f'Distributor "{dist}" ki team se alert:', ""]
    if data["activation"]:
        lines.append(f"🔴 {_fmt(cut)} tak active nahi huye:")
        for r in data["activation"]:
            lines.append(f"  • {_role(r)} (active: {_fmt(r['active_time'])})")
        lines.append("")
    if data["target_lag"]:
        lines.append("🟡 Target lag:")
        for r in data["target_lag"]:
            lines.append(f"  • {_role(r)}: {int(r['achievement'])}/{int(r['target'])} MNP")
        lines.append("")
    lines.append("Kripya dhyaan dein.")
    return "\n".join(lines)

def zsm_summary(zsm, tsm_buckets):
    lines = [f"📊 Hi {zsm}", "", "Aapke team ke alerts:", ""]
    total = 0
    for tsm, dists in tsm_buckets.items():
        lines.append(f"👤 {tsm}:")
        for dist, data in dists.items():
            if data["activation"]:
                names = ", ".join(_role(r) for r in data["activation"])
                lines.append(f"  🔴 {dist} — active nahi: {names}")
                total += len(data["activation"])
            for r in data["target_lag"]:
                lines.append(f"  🟡 {dist} — {_role(r)}: {int(r['achievement'])}/{int(r['target'])} MNP")
                total += 1
        lines.append("")
    lines.append(f"Total: {total} alerts")
    return "\n".join(lines)

def broadcast_message(source_tsm, dists):
    lines = [f"📢 Broadcast — ZSM not mapped for {source_tsm}", ""]
    for dist, data in dists.items():
        lines.append(f'Distributor "{dist}":')
        for r in data["activation"]:
            lines.append(f"  🔴 {_role(r)} — active nahi by cutoff")
        for r in data["target_lag"]:
            lines.append(f"  🟡 {_role(r)}: {int(r['achievement'])}/{int(r['target'])} MNP")
        lines.append("")
    return "\n".join(lines)
