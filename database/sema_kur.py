"""Tablo kurulumunun islem-guvenli tek yardimcisi.

Ek semalarin TEK kaynagi database/ekler (EK_SEMALAR); migrate() acilista hepsini kurar. Servisler, migrate gormemis
(el yapimi / eski) veritabanlarinda da calissin diye ilk kullanimda ayni SEMA metnini `sema_uygula` ile yeniden uygular.
sqlite3'un executescript'i bekleyen islemi COMMIT ettigi icin (Database.islem() atomikligini bozar) burada ifadeler
TEK TEK execute edilir: DDL SQLite'ta islemseldir, dis islem geri alinirsa kurulum da geri alinir.
"""
import sqlite3


def ifadeler(sema):
    """SEMA metni -> tam SQL ifadeleri listesi (sqlite3.complete_statement ile; tetikleyici govdesindeki ';' bolmez)."""
    sonuc, parca = [], ""
    for satir in str(sema).splitlines(keepends=True):
        parca += satir
        if sqlite3.complete_statement(parca):
            if parca.strip().strip(";").strip():
                sonuc.append(parca.strip())
            parca = ""
    if parca.strip():
        sonuc.append(parca.strip())
    return sonuc


def sema_uygula(conn, *semalar):
    """Her SEMA metnini ifade ifade uygular (CREATE ... IF NOT EXISTS; tekrar calismasi zararsiz). Commit etmez:
    cagiran islemin parcasi olur (islem disinda sqlite3'un ortuk islemi bir sonraki commit'te yazar)."""
    for sema in semalar:
        for ifade in ifadeler(sema):
            conn.execute(ifade)
