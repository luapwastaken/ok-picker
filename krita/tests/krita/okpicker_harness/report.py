"""The run's log and results, waiting for Krita, and `section`, which wraps a group of checks."""

import json
import os
import random
import time
import traceback
from krita import Krita
from PyQt5.QtCore import QCoreApplication, QEvent, QEventLoop
from PyQt5.QtWidgets import QApplication


OUT = os.environ.get("OKH_OUT", ".")


PHASE = os.environ.get("OKH_PHASE", "1")


SAMPLES = os.environ.get("OKH_SAMPLES", "")


T0 = time.time()


R = {"checks": [], "sections": {}, "facts": {}, "exceptions": [], "timing": {}, "screenshots": [], "skipped": []}


K = Krita.instance()


rng = random.Random(20261003)


def log(*a):
    with open(os.path.join(OUT, "harness-%s.log" % PHASE), "a", encoding="utf-8") as f:
        f.write("[%7.2f] %s\n" % (time.time() - T0, " ".join(str(x) for x in a)))


def save():
    with open(os.path.join(OUT, "results-%s.json" % PHASE), "w", encoding="utf-8") as f:
        json.dump(R, f, indent=1, default=str)


def hook(t, v, tb):
    text = "".join(traceback.format_exception(t, v, tb))
    R["exceptions"].append(text)
    log("EXCEPTION (uncaught, in a Qt slot or timer)", text)


def check(name, ok, detail=""):
    """Notes a check; gives back whether it passed."""
    R["checks"].append({"name": name, "ok": bool(ok), "detail": str(detail)})
    log("CHECK", "PASS" if ok else "FAIL", name, "|", detail)
    return bool(ok)


def pump():
    """processEvents does not deliver deleteLater() events queued inside a nested loop, so views and widgets that
    Krita closes would stay alive until the harness returned to the main loop. Deliver them explicitly."""
    QApplication.processEvents(QEventLoop.AllEvents, 20)
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def wait(ms):
    end = time.time() + ms / 1000
    while True:
        pump()
        if time.time() >= end:
            return
        time.sleep(0.004)


def wait_until(pred, seconds=6.0):
    end = time.time() + seconds
    while time.time() < end:
        pump()
        try:
            if pred():
                return True
        except Exception:
            pass
        time.sleep(0.01)
    return False


def finish():
    log("quitting (results saved)")
    save()
    os._exit(0)


class Stat:
    def __init__(self):
        self.v = []

    def add(self, x):
        self.v.append(float(x))

    def summary(self):
        if not self.v:
            return {"n": 0}
        s = sorted(self.v)
        return {
            "n": len(s),
            "max": s[-1],
            "mean": sum(s) / len(s),
            "p99": s[min(len(s) - 1, int(len(s) * 0.99))],
            "min": s[0],
        }


def section(name):
    def deco(fn):
        def run():
            log("=== section", name)
            t = time.time()
            try:
                data = fn()
                R["sections"][name] = {"ok": True, "data": data, "seconds": round(time.time() - t, 2)}
            except Exception:
                R["sections"][name] = {"ok": False, "error": traceback.format_exc()}
                check("section %s ran to the end" % name, False, traceback.format_exc().splitlines()[-1])
                log(traceback.format_exc())
            save()

        return run

    return deco


THEME = os.environ.get("OKH_THEME", "dark")
