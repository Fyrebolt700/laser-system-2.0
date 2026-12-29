; Position-only pulse-site program (engraver-frame mm).
; 272um contact fibre. Set work zero (G92 X0 Y0) at fiducial
;   A and align the stone so +X points toward fiducial B.
; Laser firing is intentionally NOT actuated here -- moves only.
G21 ; mm
G90 ; absolute
G17 ; XY plane
; --- registration check: visit A then B, confirm alignment ---
G0 X0.000 Y0.000
G4 P1.0 ; this is A (0,0)
G0 X4.879 Y0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.8 duration=200 standoff=0.0
G0 X0.450 Y0.037 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=200 standoff=0.0
G0 X1.049 Y0.448 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.8 duration=5 standoff=0.0
G0 X1.651 Y0.784 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=200 standoff=0.0
G0 X2.488 Y0.832 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=1.0 duration=5 standoff=0.0
G0 X3.600 Y0.761 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.8 duration=5 standoff=0.0
G0 X1.920 Y0.044 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=1.0 duration=5 standoff=0.0
G0 X1.036 Y-0.476 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.6 duration=5 standoff=0.0
G0 X2.618 Y0.194 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.6 duration=200 standoff=0.0
G0 X3.251 Y0.128 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=1.0 duration=200 standoff=0.0
G0 X1.890 Y-0.798 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=200 standoff=0.0
G0 X0.893 Y-1.183 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.8 duration=200 standoff=0.0
G0 X2.694 Y-0.754 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.6 duration=5 standoff=0.0
G0 X3.746 Y-0.256 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.8 duration=5 standoff=0.0
G0 X4.388 Y0.069 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=5 standoff=0.0
G0 X3.526 Y-0.888 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.6 duration=5 standoff=0.0
G0 X2.340 Y-1.568 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.8 duration=200 standoff=0.0
G0 X1.571 Y-1.522 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=1.0 duration=200 standoff=0.0
G0 X3.109 Y-1.535 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
