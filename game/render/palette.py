"""The one shared palette: warm, soft, and small. Ramps run dark to light."""

INK = (43, 38, 48)
CREAM = (255, 246, 224)

MEADOW = ((139, 178, 142), (132, 172, 136))   # the two ground shades
GRASS = ((79, 130, 88), (113, 158, 114), (139, 178, 142), (168, 200, 154))
LEAF = ((58, 100, 82), (79, 130, 88), (111, 160, 92), (156, 192, 104))
WOOD = ((92, 62, 58), (128, 88, 70), (168, 122, 86))
SOIL = (WOOD[0], (112, 78, 68), (138, 98, 78), WOOD[2])
SKIN = ((204, 142, 112), (240, 190, 150), (252, 214, 176))
STRAW = ((190, 138, 72), (226, 180, 96), (246, 214, 134))
BLUE = ((70, 92, 132), (98, 130, 168), (136, 170, 196))
CLAY = ((156, 82, 78), (200, 112, 94), (232, 152, 116))
ORANGE = (238, 146, 70)
RED = (206, 74, 72)
PLUM = ((112, 74, 140), (164, 116, 178))

VOID = (52, 62, 72)        # beyond the edge of the world

# Tints, multiplied into other colors.
FOG = (118, 128, 158)      # locked land
WET = (176, 170, 196)      # watered soil
GHOST_OK = (150, 235, 150)     # building preview that fits
GHOST_BAD = (245, 120, 120)    # ...and one that does not
DAWN = (255, 226, 204)
DUSK = (255, 206, 168)
TWILIGHT = (160, 146, 204)
NIGHT = (108, 116, 184)
LAMP = ((150, 134, 172), (198, 158, 150), (240, 204, 152), (255, 236, 188))    # lantern light, outside to inside
TINTS = ("FOG", "WET", "GHOST_OK", "GHOST_BAD", "DAWN", "DUSK", "TWILIGHT", "NIGHT", "LAMP",
         "TINTS")
