class AgroError(Exception):
    """Kullanıcıya gösterilecek, beklenen bir hata (veri yok, geometri hatalı, ...).
    Komut satırı bunu yakalayıp mesajı yazar; servis katmanı 4xx olarak döner."""
