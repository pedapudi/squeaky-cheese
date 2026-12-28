"""What printing and hands allow. Every number here has its reason beside it, in millimetres."""

# --- printing ---
WALL = 2.0    # a thinner wall or floor bends and tears, whatever the nozzle. Walls of 2 mm between pockets, printed with a 0.8 mm nozzle, came out whole
TONGUE = 4.0  # a wall that is held at one end only, such as between two notches at the edge. A finger that pushes such a wall 34 mm tall
              # and 8 mm wide with 10 N stresses it to 16 MPa, about half of what printed layers of PLA hold
BRIDGE = 10   # the widest flat ceiling without a support. It prints as a bridge that rests on its sides. General printing practice, and one
              # of 22 mm came out with loose strands. Only the hollows over the pads in the full-height bins are wider, 30 mm
STRAND = 5    # most that a strand of a wider ceiling spans between the ribs of its support: half of BRIDGE, so that it sags less.
              # Printed once with a 0.8 mm nozzle: the support came out cleanly, and the insert sat flat on the floor of the bin
LAYER = 0.6   # the thickest layer that slicers offer, as a part of the nozzle width: 0.24 mm for a 0.4 mm nozzle in the Bambu Lab profiles
HANG = 1.0    # from a raised part of the floor to the ceiling of its hollow. The first strands of a bridge have nothing below them, so they
              # stay round and hang 0.2 mm below their layer with a 0.8 mm nozzle, and they sag. With 0.5 mm, printed inserts rocked on the bump.
              # With 1 mm they sit flat
ROUND = 8     # radius of the upright corners. A print starts to peel off the bed at its corners, sharp ones first
NOZZLES = (0.4, 0.6, 0.8)  # the common sizes above the 0.2 mm nozzle, which would take days for an insert
LARGE = 256   # an insert longer than this takes several times the plastic of a bin insert and gets the 0.8 mm nozzle
GAUGE = 22    # height of the fit gauge: above the room for the holder feet of the small bins, where the insert comes closer to the holders
BRIM = 5      # most the brim reaches out from a part, the value in the Bambu Lab profiles
BRIM_GAP = 0.22  # between the brim and the part, along the whole edge. Closer, the brim fuses to the part and does not peel off. Wider, it no
              # longer holds the edge down against warping. It peeled well on one insert, printed in PLA with a 0.8 mm nozzle, and Bambu
              # Studio's own brim leaves 0.21 to 0.23 mm, measured in sliced files. Where too wide begins has not been tested
FIRST_LINE = {0.4: 0.5, 0.6: 0.62, 0.8: 0.82}  # width of the lines in the first layer in the Bambu Lab profiles, for each nozzle

# --- hands ---
FINGER = 20   # width of a finger slot or notch, an adult fingertip with room to move
GRIP = 13     # thickness of an adult fingertip: depth of a finger notch, and the most room that is shared out beside an object
GRASP = 60    # the widest object that thumb and finger comfortably pinch
HAND = 60     # width of a notch for three fingers, for inserts too wide to lift with one hand
SPAN = 120    # the widest insert that one hand lifts, thumb on one side and finger on the other
HOOK = 5      # how far the undercut of a notch reaches under the insert, to lift with the pad of the finger
LIP = 10      # insert above the undercut, thick enough to lift by. Also the least height of an insert
PINCH = 8     # how far an object without a finger slot stands out of its pocket. Tried with circuit boards in a printed insert
REACH = 7.7   # clear space beside a pinched object. Tried with circuit boards, which lean in their pockets and so make more room.
              # An object that cannot lean needs up to GRIP, so a layout spreads the objects that far where it can
STEP = 6      # how much higher every second one of such objects stands, so that fingers reach past its neighbours. Tried in the same insert

# --- two tiers ---
POST = 6      # how far the posts under an upper tier reach in from the corners. The gap to the bin and the bevels leave 4 mm of that to stand on
HEAD = 1      # room between the tallest object in the lower tier and the upper tier, for objects that are a little taller than entered

# --- numbers ---
GRAIN = 0.01  # positions and depths are rounded to this, so a fault smaller than this is not one
