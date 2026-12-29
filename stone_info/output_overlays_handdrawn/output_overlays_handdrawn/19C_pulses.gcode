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
G0 X7.326 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.8 duration=200 standoff=0.0
G0 X4.307 Y3.341 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=1.0 duration=5 standoff=0.0
G0 X5.240 Y3.022 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=200 standoff=0.0
G0 X3.552 Y2.910 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=200 standoff=0.0
G0 X2.948 Y3.204 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=1.0 duration=200 standoff=0.0
G0 X4.369 Y2.323 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.6 duration=5 standoff=0.0
G0 X5.552 Y1.510 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=1.0 duration=5 standoff=0.0
G0 X2.696 Y2.518 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.8 duration=5 standoff=0.0
G0 X1.875 Y2.761 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.8 duration=200 standoff=0.0
G0 X3.221 Y1.791 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=1.0 duration=5 standoff=0.0
G0 X3.946 Y1.504 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=200 standoff=0.0
G0 X4.820 Y0.974 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.6 duration=5 standoff=0.0
G0 X5.711 Y0.851 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.6 duration=200 standoff=0.0
G0 X6.721 Y0.322 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.6 duration=200 standoff=0.0
G0 X5.180 Y0.455 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=5 standoff=0.0
G0 X2.178 Y1.775 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=1.0 duration=200 standoff=0.0
G0 X2.652 Y1.234 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.6 duration=5 standoff=0.0
G0 X3.372 Y1.071 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.8 duration=5 standoff=0.0
G0 X4.423 Y0.302 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=1.0 duration=5 standoff=0.0
G0 X5.728 Y-0.010 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.8 duration=5 standoff=0.0
G0 X5.134 Y-0.488 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.8 duration=5 standoff=0.0
G0 X3.722 Y0.497 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=5 standoff=0.0
G0 X3.009 Y0.529 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=1.0 duration=200 standoff=0.0
G0 X1.947 Y0.749 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.8 duration=200 standoff=0.0
G0 X4.039 Y-0.572 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=0.6 duration=200 standoff=0.0
G0 X3.317 Y-0.218 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.6 duration=5 standoff=0.0
G0 X2.656 Y0.019 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=0.6 duration=5 standoff=0.0
G0 X1.300 Y0.285 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.8 duration=200 standoff=0.0
G0 X1.954 Y-0.030 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=0.8 duration=5 standoff=0.0
G0 X0.634 Y0.070 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
