import pandas as pd
from fuzzywuzzy import process
from datetime import datetime, time

STANDARD_COLUMNS = {
    # TSM ko ab UTM, RTM, Manager sabhi se pehchanega
    "tsm":          ["tsm", "tsm name", "manager", "tl", "team leader", "tm", "utm", "rtm", "utm_rtm_name", "rtm_name", "utm name", "rtm name"],
    # Photo mein Distributor ki jagah "Channel Name" likha hai
    "distributor":  ["distributor", "dist", "dealer", "party", "firm", "channel name", "channel"],
    # Photo mein Profile ki jagah "Name" likha hai
    "profile_name": ["profile name", "name", "person", "promoter", "employee name", "profile"],
    # Photo mein Tag ki jagah "jul'26-Tag" jaisa kuch hai
    "profile_tag":  ["tag", "role", "designation", "type", "profile type", "category"],
    "active_time":  ["first active", "login time", "punch in", "active time", "activation"],
    "target":       ["target", "mnp target", "today target", "daily target"],
    "achievement":  ["achievement", "mnp", "done", "current", "mtd", "achieved", "ftd mnp"],
}
MATCH_THRESHOLD = 60 # Thoda kam kiya taki 'jul'26-Tag' easily pakad le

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
            
        p_name = str(g("profile_name")).strip() if g("profile_name") and not pd.isna(g("profile_name")) else "Unknown"
        p_tag = str(g("profile_tag")).strip() if g("profile_tag") and not pd.isna(g("profile_tag")) else "Profile"

        rows.append({
            "tsm": str(tsm_val).strip(),
            "distributor": str(g("distributor") or "").strip() or "Unknown",
            "profile_name": p_name,
            "profile_tag": p_tag,
            "active_time": parse_time(g("active_time")),
            "target": parse_number(g("target")),
            "achievement": parse_number(g("achievement")),
        })
    return rows, det, []
