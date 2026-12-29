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
G0 X2.485 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.8 duration=200 standoff=0.0
G0 X0.722 Y0.299 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=200 standoff=0.0
G0 X1.590 Y0.501 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=5 standoff=0.0
G0 X2.102 Y0.119 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=5 standoff=0.0
G0 X0.729 Y-0.416 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.8 duration=5 standoff=0.0
G0 X1.620 Y-0.353 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.6 duration=200 standoff=0.0
G0 X1.181 Y-0.853 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
