import logging
from core.clock import Clock
from settings.manager import SettingsManager
from services.course_service import CourseService
from services.work_service import WorkService
from services.break_service import BreakService
from services.penalty_service import PenaltyService
from services.debt_service import DebtService
from services.daily_log_service import DailyLogService
from services.stats_service import StatsService
from services.notification_service import NotificationService
from services.oturum_meta_servisi import OturumMetaServisi

_log = logging.getLogger("derstakip.servisler")
class ServiceContainer:
    def __init__(self, db, clock=None):
        self.db = db; self.clock = clock or Clock()
        self.settings = SettingsManager(db)
        self.courses = CourseService(db, self.settings, self.clock)
        self.breaks = BreakService(db, self.clock, self.settings)
        self.penalties = PenaltyService(db, self.breaks, self.courses, self.clock)
        self.work = WorkService(db, self.courses, self.breaks, self.clock, ayar=self.settings)
        self.debts = DebtService(db, self.settings, self.clock)
        self.stats = StatsService(db, self.courses, self.settings, self.clock)
        self.notifications = NotificationService(db, self.settings, self.clock)
        self.oturum_meta = OturumMetaServisi(db, self.courses, self.clock, molalar=self.breaks)
        self.daily_log = DailyLogService(
            db, self.work, self.courses, self.breaks,
            self.penalties, self.settings, self.clock
        )
        # Saat ileriyken yazilmis (gelecek tarihli) oturumlar hedef/borc/seri hesabindan once yoksayilir
        from services.gelecek_oturum import gelecek_oturumlari_onar
        gelecek_oturumlari_onar(self)
        # Borc devri: program (plan/iptal/gun bazli calisma) ile baglanir; acilista gecmis gunler islenir
        try:
            from services.program_servisi import ProgramServisi
            from core.ayar_gevsetme import uygula_vadesi_gelenler
            uygula_vadesi_gelenler(self.settings)      # acilista vadesi gelen ertelenmis gevsetmeler
            program = ProgramServisi.servislerden(self)
            self.debts.baglan(program)
            self.daily_log.hedef = program.hedef           # Gunluk sayfasi hedefi hedef seridiyle ayni kaynaktan
            self.work.kapanis_dinleyicileri.append(self.debts.oturum_kapandi)   # acik kalan gecmis oturum kapaninca borc
            program.hedef.cekirdek_gecmisini_baslat()
            self.debts.calisma = self.work                 # devirden once gecmis gun oturumlari kapatilir (gun siniri)
            self.daily_log.silme_dinleyicileri.append(self.debts.oturum_kapandi)  # gecmis gunden silinen oturum: borc
            self.debts.carry_over_missing()
        except Exception as e:
            _log.warning("[Borc] baslatilamadi: %s", e, exc_info=True)


