"""A small proportional pixel font, up to 5x8 pixels per letter.

Each letter is five columns; the lowest bit of a column is its top pixel.
"""

import pygame

HEIGHT = 8
LINE = 10
_SPACE = 3
_DATA = """
0000000000 00005F0000 0007000700 147F147F14 242A7F2A12 2313086462 3649562050 0000030000
001C224100 0041221C00 2A1C7F1C2A 08083E0808 0080603000 0808080808 0000606000 2010080402
3E5149453E 00427F4000 6251494946 2141454B31 1814127F10 2745454539 3C4A494930 0171090503
3649494936 064949291E 0000360000 0080560000 0008142241 1414141414 4122140800 0201510906
324979413E 7E1111117E 7F49494936 3E41414122 7F4141221C 7F49494941 7F09090901 3E4149497A
7F0808087F 00417F4100 2040413F01 7F08142241 7F40404040 7F020C027F 7F0408107F 3E4141413E
7F09090906 3E4151215E 7F09192946 4649494931 01017F0101 3F4040403F 1F2040201F 3F4038403F
6314081463 0708700807 6151494543 007F414100 0204081020 0041417F00 0402010204 4040404040
0001020400 2054545478 7F48444438 3844444420 384444487F 3854545418 00087E0902 18A4A4A47C
7F08040478 00447D4000 4080847D00 7F10284400 00417F4000 7C04180478 7C08040478 3844444438
FC24242418 18242418FC 7C08040408 4854545420 043F444020 3C4040207C 1C2040201C 3C4030403C
4428102844 1CA0A0A07C 4464544C44 0008364100 00007F0000 0041360800 0804080408
"""


def _columns() -> dict[str, list[int]]:
    letters = {}
    for code, hexed in enumerate(_DATA.split(), start=32):
        columns = list(bytes.fromhex(hexed))
        while columns and not columns[0]:
            columns.pop(0)
        while columns and not columns[-1]:
            columns.pop()
        letters[chr(code)] = columns
    return letters


class PixelFont:
    def __init__(self):
        self.letters = _columns()
        self._cache: dict[tuple, pygame.Surface] = {}

    def _advance(self, letter: str) -> int:
        columns = self.letters.get(letter, self.letters["?"])
        return len(columns) + 1 if columns else _SPACE

    def wrap(self, text: str, width: int) -> str:
        """Break lines between words."""
        lines = [""]
        for word in text.split():
            longer = f"{lines[-1]} {word}".strip()
            if self.width(longer) > width and lines[-1]:
                lines.append(word)
            else:
                lines[-1] = longer
        return "\n".join(lines)

    def width(self, text: str) -> int:
        return max(0, max(sum(map(self._advance, line)) - 1 for line in text.split("\n")))

    def size(self, text: str) -> tuple[int, int]:
        return self.width(text), HEIGHT + LINE * text.count("\n")

    def render(self, text: str, color) -> pygame.Surface:
        """An image of the text (newlines allowed). Shared: copy it before changing it."""
        key = (text, tuple(color))
        image = self._cache.get(key)
        if image is None:
            if len(self._cache) > 600:
                self._cache.clear()
            width, height = self.size(text)
            image = pygame.Surface((max(1, width), height), pygame.SRCALPHA)
            for row, line in enumerate(text.split("\n")):
                x = 0
                for letter in line:
                    columns = self.letters.get(letter, self.letters["?"])
                    for dx, bits in enumerate(columns):
                        for dy in range(HEIGHT):
                            if bits >> dy & 1:
                                image.set_at((x + dx, row * LINE + dy), color)
                    x += self._advance(letter)
            self._cache[key] = image
        return image
