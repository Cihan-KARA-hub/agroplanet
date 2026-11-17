"""Zamanlanmış worker: veritabanındaki tarlaları ve sezonları işler, sonuçları engine şemasına yazar.

    py -m agro_engine worker                 bütün aktif tarlalar
    py -m agro_engine worker --field 12      tek tarla

Worker agro-web'i bilmez; yalnızca app şemasını okur, engine şemasına yazar ve görselleri
görsel deposuna koyar. Her çalıştırma idempotent: aynı günü tekrar işlemek satırları günceller.
"""
