"""Progress and info messages. Computation code does not print directly, it writes to a Reporter:
to the screen on the command line, to the log in the service, or nowhere."""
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
