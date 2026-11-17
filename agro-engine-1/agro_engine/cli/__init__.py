"""Command line: a single entry point.

    py -m agro_engine sulama   ...   replay a past season with the water balance
    py -m agro_engine hastalik ...   disease risk from weather data
    py -m agro_engine uydu seri|hasar|goruntu|fenoloji ...   Sentinel-2
    py -m agro_engine radar    ...   Sentinel-1 wetness (rain / irrigation)
    py -m agro_engine worker   ...   process fields and write to the database (scheduled job)

For each command's options: py -m agro_engine <command> --help
"""
from __future__ import annotations

import argparse
import warnings

from ..errors import AgroError


def main(argv=None):
    # hide library version warnings that do not concern the user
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
