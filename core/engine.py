def earned_break_seconds(net, wm, bm, reward_mult=1.0):
    if net <= 0 or wm <= 0 or bm <= 0: return 0
    base = net * (bm / wm)
    return int(round(base * max(0.0, reward_mult)))

def earned_break_exact(net, wm, bm, reward_mult=1.0):
    """Yuvarlamasiz odul (saniye, kesirli): parca parca verilen odulde kesir oturum boyunca tasinir."""
    if net <= 0 or wm <= 0 or bm <= 0: return 0.0
    return float(net) * (bm / wm) * max(0.0, reward_mult)

def apply_multiplier(s, m):
    """Ceza = asim saniyesi * katsayi (services/penalty_service)."""
    if s <= 0 or m <= 0: return 0
    return int(round(s * m))

def split_penalty(bal, pen):
    """Ceza bakiyeden dusulen ve borca kalan olarak ikiye ayrilir: (dusulen, borc) (services/penalty_service)."""
    if pen <= 0: return 0, 0
    d = min(max(bal, 0), pen)
    return d, pen - d
