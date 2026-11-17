"""Grafikler ve haritalar (matplotlib yalnızca bu pakette)."""


def plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as pyplot
    return pyplot
