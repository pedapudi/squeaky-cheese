"""Print volumes that a single part can use, as (width, depth, height) in mm.

The sizes come from the printer profiles of Bambu Studio 2.9 and OrcaSlicer, read in December 2026. Two rules turn
a profile into one box:

- Where the slicer blocks a corner of the plate, the box is the larger rectangle beside that corner.
- On a printer with two fixed nozzles, a part in one material can use only what one nozzle reaches.
"""
PRINTERS = {
    "Bambu Lab A1": (256, 256, 256),
    "Bambu Lab A1 mini": (180, 180, 180),
    "Bambu Lab A2L": (330, 320, 325),
    "Bambu Lab H2C": (325, 320, 320),  # each nozzle reaches part of the 330 mm bed
    "Bambu Lab H2D, H2D Pro": (325, 320, 320),  # each nozzle reaches 325 mm of the 350 mm bed
    "Bambu Lab H2S": (340, 320, 340),
    "Bambu Lab H3C": (330, 320, 325),
    "Bambu Lab P1P, P1S": (238, 256, 250),  # 18 x 28 mm at a corner is blocked
    "Bambu Lab P2S": (256, 256, 256),
    "Bambu Lab P3C": (256, 256, 260),
    "Bambu Lab X1, X1 Carbon, X1E": (238, 256, 250),  # 18 x 28 mm at a corner is blocked
    "Bambu Lab X2D": (256, 256, 260),  # the main nozzle; the second one reaches 235.5 mm
    "Anycubic Kobra 3": (251, 251, 260),  # 2 mm along every edge is blocked
    "Anycubic Kobra S1": (250, 250, 250),
    "Creality Ender-3 V3, V3 SE": (220, 220, 250),
    "Creality Hi": (260, 260, 300),
    "Creality K1, K1C, K1 SE": (220, 220, 250),
    "Creality K1 Max": (300, 300, 300),
    "Creality K2": (260, 260, 260),
    "Creality K2 Plus": (350, 350, 350),
    "Elegoo Centauri, Centauri Carbon": (246, 256, 256),  # 10 x 20 mm at a corner is blocked
    "Elegoo Neptune 4, 4 Pro": (230, 230, 265),
    "Flashforge Adventurer 5M, 5M Pro": (220, 220, 220),
    "Prusa CORE One": (250, 220, 270),
    "Prusa CORE One L": (300, 300, 330),
    "Prusa MINI": (180, 180, 180),
    "Prusa MK4, MK4S": (250, 210, 220),
    "Prusa XL": (360, 360, 360),
    "Qidi Q2": (259, 270, 256),  # 11 x 16 mm at a corner is blocked
    "Snapmaker U1": (270, 270, 270),
    "Sovol SV08": (350, 350, 345),
    "Voron 2.4 350": (350, 350, 325),
}
DEFAULT = (256, 256, 250)  # the most common size in the list
