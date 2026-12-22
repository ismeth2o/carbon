"""core.timeline.clip_intervals: eski karesel surumle birebir ayni sonuc ve buyuk girdide hiz."""
import random
import time

from core.timeline import PRIORITY, clip_intervals, totals_by_type


def _eski_clip(intervals):
    """Eski O(n^2) surum (referans): her aralik, o ana dek yerlestirilen tum parcalarla karsilastirilir."""
    ordered = sorted(intervals, key=lambda x: (-PRIORITY.get(x[2], 0), x[0]))
    occupied, result = [], []
    for start, end, typ in ordered:
        if end <= start:
            continue
        segs = [(start, end)]
        for os_, oe in occupied:
            new = []
            for s, e in segs:
                if e <= os_ or s >= oe:
                    new.append((s, e))
                else:
                    if s < os_:
                        new.append((s, os_))
                    if e > oe:
                        new.append((oe, e))
            segs = new
        for s, e in segs:
            result.append((s, e, typ))
            occupied.append((s, e))
    return result


_TURLER = list(PRIORITY) + ["bilinmeyen"]


def _rastgele(r, n, yayilim, tamsayi=True):
    out = []
    for _ in range(n):
        s = r.randint(0, yayilim) if tamsayi else r.uniform(0, yayilim)
        uz = r.randint(-3, yayilim // 4) if tamsayi else r.uniform(-3, yayilim / 4)
        out.append((s, s + uz, r.choice(_TURLER)))
    return out


def test_rastgele_girdilerde_eski_surumle_ayni():
    r = random.Random(20261220)
    for tur in range(3000):
        n = r.randint(0, 25)
        yayilim = r.choice([5, 20, 100, 1000])
        ivs = _rastgele(r, n, yayilim, tamsayi=(tur % 3 != 0))
        assert clip_intervals(ivs) == _eski_clip(ivs), ivs


def test_bilinen_ornekler():
    assert clip_intervals([]) == []
    assert clip_intervals([(5, 5, "work"), (7, 3, "paused")]) == []
    # duraklatma calismanin ortasini keser
    assert clip_intervals([(0, 100, "work"), (40, 60, "paused")]) == [(40, 60, "paused"), (0, 40, "work"),
                                                                       (60, 100, "work")]
    # bitisik kaplanmis parcalar arasindaki bosluk yok: tek parca
    assert clip_intervals([(0, 5, "paused"), (5, 10, "paused"), (0, 20, "work")]) == [
        (0, 5, "paused"), (5, 10, "paused"), (10, 20, "work")]
    # ayni oncelikte cakisan iki calisma: sonraki yalniz bos kismi alir
    assert clip_intervals([(0, 10, "work"), (5, 15, "work")]) == [(0, 10, "work"), (10, 15, "work")]
    assert totals_by_type(clip_intervals([(0, 100, "work"), (40, 60, "paused")])) == {"paused": 20, "work": 80}


def test_tipik_oturum_dizisi_ayni():
    """Gercek kullanim: zaman sirali, cakismasiz calisma/duraklama dizisi + ustune binen mola."""
    r = random.Random(7)
    t, ivs = 0.0, []
    for i in range(400):
        uz = r.uniform(1, 600)
        ivs.append((t, t + uz, "work" if i % 2 == 0 else "paused"))
        t += uz
    ivs.append((1000.0, 5000.0, "planned_break"))
    assert clip_intervals(ivs) == _eski_clip(ivs)


def test_buyuk_girdide_hizli():
    """Kamera titremesiyle on binlerce olay: eski surum 4000 olayda ~1 sn suruyordu."""
    r = random.Random(1)
    t, ivs = 0.0, []
    for i in range(40000):
        uz = r.uniform(0.5, 30)
        ivs.append((t, t + uz, "work" if i % 2 == 0 else "paused"))
        t += uz
    for _ in range(2000):                         # dagnik, ust uste binen yuksek oncelikli araliklar
        s = r.uniform(0, t)
        ivs.append((s, s + r.uniform(1, 5000), r.choice(["planned_break", "need_break"])))
    bas = time.perf_counter()
    sonuc = clip_intervals(ivs)
    sure = time.perf_counter() - bas
    assert sure < 2.0, sure
    toplam = sum(e - s for s, e, _ in sonuc)
    birlesim, son = 0.0, float("-inf")            # parcalar ortusmez: toplam = araliklarin birlesim uzunlugu
    for s, e, _ in sorted(ivs):
        if e > son:
            birlesim += e - max(s, son)
            son = e
    assert abs(toplam - birlesim) < 1e-6 * birlesim
