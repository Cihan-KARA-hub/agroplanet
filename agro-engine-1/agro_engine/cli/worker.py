"""py -m agro_engine worker: processes the fields in the database and writes the results to the engine schema.

Runs as a scheduled job once a day (e.g. 04:00). On the first run it processes all seasons
of every field (including past seasons); on later runs the satellite images
come from the cache and only new passes are downloaded.

The connection and image folder come from environment variables (same values as agro-web):
    AGRO_DB_URL     postgresql://agro_engine:agro_engine_dev@localhost:5432/agro
    AGRO_ASSET_DIR  ~/agro-data/assets

Examples:
    py -m agro_engine worker
    py -m agro_engine worker --field 2
    py -m agro_engine worker --cevrimdisi --atla radar     (cache only, without radar)

Installation: py -m pip install "psycopg[binary]" (and the satellite/radar extras: README)
"""
from __future__ import annotations

import argparse
import os
from datetime import date

from .. import __version__
from ..errors import AgroError
from ..reporting import ConsoleReporter

DEFAULT_DB = "postgresql://agro_engine:agro_engine_dev@localhost:5432/agro"
DEFAULT_ASSETS = os.path.join(os.path.expanduser("~"), "agro-data", "assets")
STEPS = ("hava", "uydu", "radar", "hastalik")


def register(sub):
    p = sub.add_parser("worker", help="Tarlaları işleyip veritabanına yaz (zamanlanmış görev)",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--field", type=int, help="Yalnızca bu tarla")
    p.add_argument("--db", default=os.environ.get("AGRO_DB_URL", DEFAULT_DB))
    p.add_argument("--assets", default=os.environ.get("AGRO_ASSET_DIR", DEFAULT_ASSETS))
    p.add_argument("--bugun", type=date.fromisoformat, default=None,
                   help="Hesaplamada 'bugün' sayılacak gün (varsayılan: bugün)")
    p.add_argument("--cevrimdisi", action="store_true", help="Uydu ve radar için yalnızca önbellek")
    p.add_argument("--atla", action="append", default=[], choices=STEPS, help="Bu adımı çalıştırma")
    p.add_argument("--workers", type=int, default=8)
    p.set_defaults(func=run)


def run(args):
    try:
        import psycopg
    except ImportError:
        raise AgroError('psycopg kurulu değil: py -m pip install "psycopg[binary]"')
    from ..worker.assets import LocalAssetStore
    from ..worker.pipeline import FieldPipeline
    from ..worker.repository import EngineRepository
    from ..worker.sources import LiveSources

    today = args.bugun or date.today()
    rep = ConsoleReporter()
    try:
        conn = psycopg.connect(args.db)
    except psycopg.OperationalError as e:
        raise AgroError(f"Veritabanına bağlanılamadı ({e}). agro-web klasöründe 'docker compose up -d' çalıştı mı?")
    with conn:
        repo = EngineRepository(conn, __version__)
        fields = repo.load_targets(args.field)
        if not fields:
            raise AgroError("İşlenecek tarla yok (arşivlenmemiş tarla bulunamadı).")
        run_id = repo.start_run()
        pipeline = FieldPipeline(repo, LiveSources(args.cevrimdisi, args.workers, rep),
                                 LocalAssetStore(args.assets), today, rep, set(args.atla))
        statuses = []
        for f in fields:
            res = pipeline.run(f)
            repo.record_field(run_id, f.id, res.status, res.steps, "\n".join(res.errors) or None)
            statuses.append(res.status)
        overall = "ok" if all(s == "ok" for s in statuses) else (
            "failed" if all(s == "failed" for s in statuses) else "partial")
        repo.finish_run(run_id, overall)
    print(f"\nÇalışma #{run_id}: {overall} ({len(fields)} tarla). Görseller: {args.assets}")
