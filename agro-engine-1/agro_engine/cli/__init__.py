"""Komut satırı: tek giriş noktası.

    py -m agro_engine sulama   ...   geçmiş sezonu su dengesiyle oynat
    py -m agro_engine hastalik ...   hava verisinden hastalık riski
    py -m agro_engine uydu seri|hasar|goruntu|fenoloji ...   Sentinel-2
    py -m agro_engine radar    ...   Sentinel-1 ıslaklık (yağmur / sulama)
    py -m agro_engine worker   ...   tarlaları işleyip veritabanına yaz (zamanlanmış görev)

Her komutun seçenekleri için: py -m agro_engine <komut> --help
"""
from __future__ import annotations

import argparse
import warnings

from ..errors import AgroError


def main(argv=None):
    # kütüphanelerin kullanıcıyı ilgilendirmeyen sürüm uyarılarını gizle
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    warnings.filterwarnings("ignore", category=PendingDeprecationWarning)
    from . import hastalik, radar, sulama, uydu, worker

    p = argparse.ArgumentParser(prog="agro_engine", description="Tarla analiz motoru")
    sub = p.add_subparsers(dest="komut", required=True)
    for mod in (sulama, hastalik, uydu, radar, worker):
        mod.register(sub)
    args = p.parse_args(argv)
    try:
        args.func(args)
    except AgroError as e:
        raise SystemExit(str(e))
