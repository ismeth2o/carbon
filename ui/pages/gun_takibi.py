"""Sayfa "bugun"u gosterirken gun donerse (04:00) yeni gune gecis kurali (Qt yok).

Sayfalar acilista kurulur ve gunlerce yasar; secili gun yalniz kurulusta "bugun" idi. Kural: secim son bilinen bugundeyse
yeni gune tasinir, kullanici baska bir gune gittiyse orada kalir.
"""


class GunTakibi:
    """bugun_f: () -> date (mantiksal bugun)."""

    def __init__(self, bugun_f):
        self._bugun_f = bugun_f
        self.bugun = bugun_f()

    def guncelle(self, secili, tut=False):
        """Secili gunun yeni degeri. tut: ekranda kaydedilmemis yazi var; gecis onun kaydindan sonraya kalir."""
        yeni = self._bugun_f()
        if yeni == self.bugun or (tut and secili == self.bugun):
            return secili
        eski, self.bugun = self.bugun, yeni
        return yeni if secili == eski else secili
