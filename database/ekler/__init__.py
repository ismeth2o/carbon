"""Ek sema kayitlari (eklenti noktasi).

Yeni paketler kendi tablolarini burada kaydeder; database.migrations.migrate() once SCHEMA_SQL'i, sonra bu listedeki
her ogeyi sirayla calistirir. Kural: yalniz ekleme - CREATE TABLE/INDEX IF NOT EXISTS; mevcut tablolara ALTER/DROP yok.

Oge bicimi: SQL metni (executescript ile calisir) ya da db alan bir fonksiyon (fonksiyon(db)).
Ornek:  EK_SEMALAR.append("CREATE TABLE IF NOT EXISTS ornek(id INTEGER PRIMARY KEY);")
"""

EK_SEMALAR = []


def ek_sema_kaydet(sema):
    """Ayni oge iki kez eklenmez."""
    if sema not in EK_SEMALAR:
        EK_SEMALAR.append(sema)
    return sema


# ---- kayitli ek semalar
from database.ekler import aktif_durum as _aktif_durum  # noqa: E402  (P1: kalici oturum durumu)

ek_sema_kaydet(_aktif_durum.SEMA)

from database.ekler.oturum_meta import SEMA as _OTURUM_META  # noqa: E402  (P4: oturum niyeti)

ek_sema_kaydet(_OTURUM_META)

from database.ekler.hedef import SEMA as _HEDEF  # noqa: E402  (P3: uyarlanir hedef + seri)

ek_sema_kaydet(_HEDEF)

from database.ekler.gun_ozeti import SEMA as _GUN_OZETI  # noqa: E402  (P5: gun_ozeti + oturum_notu)

ek_sema_kaydet(_GUN_OZETI)

from database.ekler.hafta_ozeti import SEMA as _HAFTA_OZETI  # noqa: E402  (P9: onaylanan gelecek hafta hedefi)

ek_sema_kaydet(_HAFTA_OZETI)

from database.ekler.calisma_verisi import SEMA as _CALISMA_VERISI  # noqa: E402  (koc onerileri: soru/deneme/seri)

ek_sema_kaydet(_CALISMA_VERISI)

from database.ekler.planli_saat import SEMA as _PLANLI_SAAT  # noqa: E402  (planli saat bloklari, 2026-12-11)

ek_sema_kaydet(_PLANLI_SAAT)

from database.ekler.takvim_engel import SEMA as _TAKVIM_ENGEL  # noqa: E402  (saatli engel pencereleri, 2026-12-12)

ek_sema_kaydet(_TAKVIM_ENGEL)

from database.ekler.guvenli_saat import SEMA as _GUVENLI_SAAT  # noqa: E402  (saat yuksek su degeri)

ek_sema_kaydet(_GUVENLI_SAAT)

from database.ekler.kapanis_izi import SEMA as _KAPANIS_IZI  # noqa: E402  (engel surerken kapanis izi)

ek_sema_kaydet(_KAPANIS_IZI)

from database.ekler.takvim_acil import SEMA as _TAKVIM_ACIL  # noqa: E402  (saatli engel gunluk acil hakki, Asama 3)

ek_sema_kaydet(_TAKVIM_ACIL)
