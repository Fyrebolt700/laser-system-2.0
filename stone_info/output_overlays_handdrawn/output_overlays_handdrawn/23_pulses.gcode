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
G0 X4.375 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=1.0 duration=200 standoff=0.0
G0 X3.460 Y0.525 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=200 standoff=0.0
G0 X3.911 Y-0.034 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=5 standoff=0.0
G0 X2.674 Y1.006 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.8 duration=5 standoff=0.0
G0 X2.807 Y0.101 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=1.0 duration=5 standoff=0.0
G0 X2.072 Y1.434 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.6 duration=200 standoff=0.0
G0 X2.245 Y0.557 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.8 duration=200 standoff=0.0
G0 X1.816 Y-0.330 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.8 duration=200 standoff=0.0
G0 X1.589 Y0.715 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.8 duration=5 standoff=0.0
G0 X1.481 Y1.936 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.6 duration=5 standoff=0.0
G0 X1.183 Y0.089 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=5 standoff=0.0
G0 X0.823 Y0.739 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.6 duration=200 standoff=0.0
G0 X0.515 Y0.150 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
