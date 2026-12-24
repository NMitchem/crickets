"""Each module here is one source: a function fetch(settings, net) that returns Rows and Posts."""
import importlib, pkgutil


def names():
    return sorted(m.name for m in pkgutil.iter_modules(__path__))


def load(name):
    return importlib.import_module(f"{__name__}.{name}").fetch
