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
G0 X7.593 Y0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=200 standoff=0.0
G0 X1.352 Y0.383 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=1.0 duration=200 standoff=0.0
G0 X2.481 Y0.483 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=200 standoff=0.0
G0 X6.037 Y2.271 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=1.0 duration=5 standoff=0.0
G0 X5.130 Y1.553 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.8 duration=200 standoff=0.0
G0 X3.790 Y1.122 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.8 duration=5 standoff=0.0
G0 X2.012 Y-1.197 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.8 duration=200 standoff=0.0
G0 X4.077 Y-0.018 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.6 duration=200 standoff=0.0
G0 X6.549 Y1.387 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.6 duration=5 standoff=0.0
G0 X5.202 Y0.308 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.8 duration=5 standoff=0.0
G0 X3.183 Y-1.174 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=5 standoff=0.0
G0 X2.349 Y-2.242 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.6 duration=200 standoff=0.0
G0 X6.334 Y-0.475 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.6 duration=5 standoff=0.0
G0 X6.960 Y0.435 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
