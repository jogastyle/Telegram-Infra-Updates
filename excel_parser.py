import pandas as pd
from fuzzywuzzy import process
from datetime import datetime, time

STANDARD_COLUMNS = {
    "tsm":        ["tsm", "tsm name", "manager", "tl", "team leader", "tm"],
    "distributor":["distributor", "dist", "dealer", "party", "firm"],
    "dp":         ["dp", "delivery person", "salesman", "dsr"],
    "ao":         ["ao", "area officer", "officer"],
    "active_time":["first active", "login time", "punch in", "active time", "activation"],
    "target":     ["target", "mnp target", "today target", "daily target"],
    "achievement":["achievement", "mnp", "done", "current", "mtd", "achieved"],
}
MATCH_THRESHOLD = 65

def smart_detect_columns(df):
    raw = {col: str(col).lower().strip().replace("_", " ") for col in df.columns}
    detected = {}
    for key, aliases in STANDARD_COLUMNS.items():
        best_col, best_score = None, 0
        for alias in aliases:
            for orig, clean in raw.items():
                score = process.extractOne(alias, [clean])[1]
                if score > best_score and score >= MATCH_THRESHOLD:
                    best_score, best_col = score, orig
        detected[key] = best_col
    return detected

def parse_time(val):
    if val is None or (isinstance(val, float) and pd.isna(val)): return None
    s = str(val).strip().upper().replace(".", "")
    if not s: return None
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p"):
        try: return datetime.strptime(s, fmt).time()
        except ValueError: pass
    if s.isdigit() and len(s) <= 4:
        s2 = s.zfill(4)
        try: return time(int(s2[:2]), int(s2[2:]))
        except ValueError: pass
    return None

def parse_number(val):
    if val is None or (isinstance(val, float) and pd.isna(val)): return None
    try: return float(str(val).replace(",", "").strip())
    except ValueError: return None

def parse_excel(path):
    df = pd.read_excel(path)
    det = smart_detect_columns(df)
    if det.get("tsm") is None or det.get("distributor") is None:
        return None, det, [k for k in ("tsm", "distributor") if det.get(k) is None]
    rows = []
    for _, r in df.iterrows():
        def g(k):
            c = det.get(k)
            return r[c] if c else None
        tsm_val = g("tsm")
        if tsm_val is None or (isinstance(tsm_val, float) and pd.isna(tsm_val)) or str(tsm_val).strip() == "":
            continue
        rows.append({
            "tsm": str(tsm_val).strip(),
            "distributor": str(g("distributor") or "").strip() or "Unknown",
            "dp": (str(g("dp")).strip() if g("dp") and not pd.isna(g("dp")) else None) or None,
            "ao": (str(g("ao")).strip() if g("ao") and not pd.isna(g("ao")) else None) or None,
            "active_time": parse_time(g("active_time")),
            "target": parse_number(g("target")),
            "achievement": parse_number(g("achievement")),
        })
    return rows, det, []
