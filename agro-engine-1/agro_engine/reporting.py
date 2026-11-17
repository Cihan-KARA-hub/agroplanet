"""İlerleme ve bilgi mesajları. Hesaplama kodu doğrudan print etmez, bir Reporter'a
yazar: komut satırında ekrana, serviste log'a ya da hiçbir yere."""
from __future__ import annotations


class Reporter:
    def info(self, msg: str) -> None:
        pass

    def progress(self, label: str, done: int, total: int) -> None:
        pass


class ConsoleReporter(Reporter):
    def info(self, msg: str) -> None:
        print(msg)

    def progress(self, label: str, done: int, total: int) -> None:
        print(f"\r  {label}: {done}/{total}" + (f" (%{100 * done // total})" if total else ""),
              end="" if done < total else "\n", flush=True)


SILENT = Reporter()
