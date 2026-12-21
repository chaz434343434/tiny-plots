from game.render import palette


def test_palette_stays_small():
    colors = set()
    for name, value in vars(palette).items():
        if name.isupper() and name not in ("FOG", "WET", "GHOST_OK", "GHOST_BAD"):
            colors.update([value] if isinstance(value[0], int) else value)
    assert 24 <= len(colors) <= 32
