"""8. guvenlik turu (2026-12-16): eklenti yukleyici (core/eklenti_yukleyici.py; korumali dosya, kullanici onayli).

(a) Tablo ad alani cakismasi: `ek_<kimlik>_` oneki belirsizdi; "site" eklentisi "site_engeli"nin `ek_site_engeli_*`
    tablosunu kendi tablosu gibi "olusturup" okuyabiliyor / silebiliyordu. Artik daha uzun onekli bilinen bir eklentinin
    ad alanina dusen ad reddedilir.
(b) Hatali bir eklenti (KeyboardInterrupt/SystemExit firlatan kur(), geri almada patlayan temizlik, durum API hatasi)
    yukleme zincirini kiriyordu; artik yalniz kendisi "hata" olur, sonrakiler yuklenir, kullaniciya tek sakin satir.
Qt'siz; gecici klasor + bellek ici SQLite (gercek derslik.db'ye dokunulmaz).
"""
import sqlite3
import textwrap
from types import SimpleNamespace

import pytest

from core import eklenti_yukleyici as ey
from core import olay_yolu as oy


class Ayar(dict):
    def get(self, k, v=None):
        return dict.get(self, k, v)

    def set(self, k, v):
        self[k] = v


def _eklenti(kok, kimlik, kur_govdesi):
    d = kok / kimlik
    d.mkdir(parents=True)
    (d / "__init__.py").write_text(textwrap.dedent(f'''
        EKLENTI = {{"ad": "{kimlik}", "surum": "1", "aciklama": "test", "izinler": []}}


        def kur(baglam):
        ''') + textwrap.indent(textwrap.dedent(kur_govdesi).strip() + "\n", "    "), encoding="utf-8")


def _yukleyici(kok, kimlikler):
    ayar = Ayar({f"eklentiler.{k}.etkin": True for k in kimlikler})
    return ey.EklentiYukleyici(ayarlar=ayar, klasor=kok, yol=oy.OlayYolu())


@pytest.fixture
def db():
    d = SimpleNamespace(conn=sqlite3.connect(":memory:"))
    yield d
    d.conn.close()


# ============================================================== (a) saf sema denetimi
def test_sema_baska_eklentinin_ad_alanini_reddeder():
    sql = "CREATE TABLE IF NOT EXISTS ek_site_engeli_veri(id INTEGER PRIMARY KEY, x TEXT);"
    assert ey.sema_dogrula(sql, "site")[1] == ["ek_site_engeli_veri"]          # eski davranis: belirsiz onek
    with pytest.raises(ValueError, match="site_engeli"):
        ey.sema_dogrula(sql, "site", {"site_engeli", "koc"})
    with pytest.raises(ValueError):
        ey.sema_dogrula("CREATE INDEX IF NOT EXISTS ek_site_ix ON ek_site_engeli_veri(x);", "site", {"site_engeli"})
    with pytest.raises(ValueError):
        ey.sema_dogrula("CREATE TABLE IF NOT EXISTS ek_site_a(id INTEGER REFERENCES ek_site_engeli_veri(id));",
                        "site", {"site_engeli"})
    # kendi ad alani ve kisa onekli komsu etkilenmez
    assert ey.sema_dogrula("CREATE TABLE IF NOT EXISTS ek_site_kayit(id INTEGER);", "site", {"site_engeli"})
    assert ey.sema_dogrula(sql, "site_engeli", {"site", "koc"})[1] == ["ek_site_engeli_veri"]
    assert ey.ad_baskasinin_mi("EK_SITE_ENGELI_VERI", "site", ["site_engeli"]) == "site_engeli"
    assert ey.ad_baskasinin_mi("ek_site_engeli_veri", "site_engeli", ["site"]) is None


def test_gercek_eklentiler_birbirinin_ad_alanina_dusmuyor():
    yk = ey.EklentiYukleyici(ayarlar=Ayar(), yol=oy.OlayYolu())
    kimlikler = [b.kimlik for b in yk.tara()]
    assert {"koc", "oyun_engelleyici", "site_engeli", "telefon_esitleme"} <= set(kimlikler)
    for k in kimlikler:
        for k2 in kimlikler:
            assert k == k2 or not ey.tablo_oneki(k2).startswith(ey.tablo_oneki(k)), (k, k2)


# ============================================================== (a) yukleyici akisi
def test_poc_kisa_adli_eklenti_baskasinin_tablosunu_ele_geciremez(tmp_path, db):
    _eklenti(tmp_path, "site_engeli", '''
        baglam.ek_sema_kaydet("CREATE TABLE IF NOT EXISTS ek_site_engeli_veri(id INTEGER PRIMARY KEY, x TEXT);")
        baglam.ek_satir_ekle("ek_site_engeli_veri", {"x": "gizli"})
    ''')
    _eklenti(tmp_path, "site", '''
        baglam.ek_sema_kaydet("CREATE TABLE IF NOT EXISTS ek_site_engeli_veri(id INTEGER PRIMARY KEY, x TEXT);")
        baglam.servis_kaydet("sizan", baglam.ek_satirlar("ek_site_engeli_veri"))
        baglam.ek_satir_sil("ek_site_engeli_veri", hepsi=True)
    ''')
    yk = _yukleyici(tmp_path, ["site", "site_engeli"])
    try:
        # site_engeli once yuklenmis olsun (veri var), sonra "site" dener
        yk.tara()
        assert yk.yukle("site_engeli", None, db).durum == ey.YUKLENDI
        b = yk.yukle("site", None, db)
        assert b.durum == ey.HATA and "site_engeli" in b.hata
        assert yk.servisler.al("sizan") is None
        assert db.conn.execute("SELECT x FROM ek_site_engeli_veri").fetchall() == [("gizli",)]
    finally:
        yk.kaldir_hepsi()


# ============================================================== (b) zincir kirilmaz
def test_poc_hatali_eklentiler_zinciri_kirmaz(tmp_path, db, capsys):
    _eklenti(tmp_path, "a_klavye", "raise KeyboardInterrupt()")
    _eklenti(tmp_path, "b_cikis", "raise SystemExit(3)")
    _eklenti(tmp_path, "c_temizlik", '''
        def patla():
            raise SystemExit("temizlikte")
        baglam.temizlik_kaydet(patla)
        raise ValueError("kurulum bozuk")
    ''')
    _eklenti(tmp_path, "d_iyi", 'baglam.servis_kaydet("iyi", 1)')
    yk = _yukleyici(tmp_path, ["a_klavye", "b_cikis", "c_temizlik", "d_iyi"])
    try:
        yk.yukle_hepsi(None, db)
        d = {b.kimlik: b.durum for b in yk.bilgiler.values()}
        assert d == {"a_klavye": ey.HATA, "b_cikis": ey.HATA, "c_temizlik": ey.HATA, "d_iyi": ey.YUKLENDI}
        assert yk.servisler.al("iyi") == 1
        uyari = yk.yukleme_uyarisi()
        assert "a_klavye" in uyari and "diğer her şey normal" in uyari and "Ayarlar" in uyari
        for kotu in ("hata yaptın", "başaramadın", "!!"):
            assert kotu not in uyari.lower()
    finally:
        yk.kaldir_hepsi()


def test_durum_api_hatasi_yalniz_o_eklentiyi_etkiler(tmp_path, db):
    _eklenti(tmp_path, "a", "pass")
    _eklenti(tmp_path, "b", 'baglam.servis_kaydet("b", 1)')

    class Api:
        def izinli(self, izinler):
            raise RuntimeError("api yok")

    yk = _yukleyici(tmp_path, ["a", "b"])
    try:
        yk.yukle_hepsi(Api(), db)
        assert {b.kimlik: b.durum for b in yk.bilgiler.values()} == {"a": ey.HATA, "b": ey.HATA}
        assert yk.yukleme_uyarisi().startswith("a, b eklentileri")
        yk2 = _yukleyici(tmp_path, ["a", "b"])
        yk2.yukle_hepsi(None, db)
        assert yk2.yukleme_uyarisi() is None and yk2.servisler.al("b") == 1
        yk2.kaldir_hepsi()
    finally:
        yk.kaldir_hepsi()


def test_okunamayan_klasor_taramayi_durdurmaz(tmp_path, monkeypatch):
    _eklenti(tmp_path, "a_bozuk", "pass")
    _eklenti(tmp_path, "b_iyi", "pass")
    gercek = type(tmp_path).is_dir

    def is_dir(self):
        if self.name == "a_bozuk":
            raise PermissionError(13, "erişim yok")
        return gercek(self)
    monkeypatch.setattr(type(tmp_path), "is_dir", is_dir)
    yk = _yukleyici(tmp_path, ["a_bozuk", "b_iyi"])
    assert [b.kimlik for b in yk.tara()] == ["b_iyi"]
