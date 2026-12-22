import json
from database.repositories import SettingsRepo
DEFAULTS = {'general.language':'tr','general.theme':'dark','general.startup_page':'main','general.autosave':True,'general.day_start_hour':4,'general.week_start_day':1,'work.daily_goal_minutes':240,'work.carry_over_enabled':True,'work.debt_max_minutes':60,'break.need_break_default_minutes':5,'break.need_break_shortcut':'Shift+PageDown','notifications.windows_enabled':True,'notifications.sound_enabled':True,'camera.enabled':False,'camera.asim_otomatik_donus':False,'oturum.niyet_sor':'dolu','general.odak_modu':True,'general.mini_pencere':False,'break.kapali_asim_ust_sinir_dk':15,'hedef.mod':'uyarlanir','hedef.cekirdek_dk':30,'hedef.carpan':1.1,'oturum.sonu_sor':True,'kapanis.saat':'23:30','kapanis.hatirlat':True,'general.yatis_hatirlatma':True,'general.yatis_saati':'00:30','general.sinav_tarihi':''}
class SettingsManager:
    def __init__(self, db):
        self.repo = SettingsRepo(db); self._c = {}
        for k, v in self.repo.all().items():
            try: self._c[k] = json.loads(v)
            except: self._c[k] = v
    def get(self, k, d=None):
        if k in self._c: return self._c[k]
        return DEFAULTS.get(k, d)
    def set(self, k, v):
        self._c[k] = v; self.repo.set(k, json.dumps(v))

    def anlik_kopya(self):
        """Kayitli tum degerlerin derin kopyasi (Ayarlar > Kaydet hepsi-ya-hic geri alma noktasi)."""
        import copy
        return copy.deepcopy(self._c)

    def geri_yukle(self, kopya):
        """Ayarlari `anlik_kopya()` anindaki haline dondurur: sonradan eklenen anahtarlar silinir, degisenler geri yazilir."""
        for k in [k for k in self._c if k not in kopya]:
            self._c.pop(k, None)
            self.repo.db.conn.execute("DELETE FROM app_settings WHERE key = ?", (k,))
        self.repo.db.conn.commit()
        for k, v in kopya.items():
            if k not in self._c or self._c[k] != v:
                self.set(k, v)
