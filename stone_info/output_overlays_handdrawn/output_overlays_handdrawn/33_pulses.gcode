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
G0 X10.543 Y0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=5 standoff=0.0
G0 X8.500 Y2.133 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=200 standoff=0.0
G0 X9.145 Y1.016 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.8 duration=5 standoff=0.0
G0 X9.790 Y-0.101 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=200 standoff=0.0
G0 X9.145 Y-1.218 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.6 duration=5 standoff=0.0
G0 X8.500 Y-0.101 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=1.0 duration=200 standoff=0.0
G0 X7.855 Y1.016 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=1.0 duration=5 standoff=0.0
G0 X7.210 Y2.133 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.8 duration=200 standoff=0.0
G0 X6.565 Y3.251 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=1.0 duration=5 standoff=0.0
G0 X7.210 Y-0.101 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=1.0 duration=200 standoff=0.0
G0 X7.855 Y-1.218 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=1.0 duration=5 standoff=0.0
G0 X7.210 Y-2.335 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.8 duration=200 standoff=0.0
G0 X6.565 Y-1.218 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.8 duration=200 standoff=0.0
G0 X6.565 Y1.016 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.8 duration=5 standoff=0.0
G0 X5.920 Y2.133 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=200 standoff=0.0
G0 X5.275 Y3.251 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.6 duration=5 standoff=0.0
G0 X4.630 Y2.133 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.6 duration=200 standoff=0.0
G0 X5.275 Y1.016 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.8 duration=5 standoff=0.0
G0 X5.920 Y-0.101 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.8 duration=5 standoff=0.0
G0 X5.920 Y-2.335 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.6 duration=200 standoff=0.0
G0 X5.275 Y-1.218 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.6 duration=5 standoff=0.0
G0 X4.630 Y-0.101 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=1.0 duration=200 standoff=0.0
G0 X3.985 Y1.016 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=1.0 duration=5 standoff=0.0
G0 X3.340 Y2.133 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=1.0 duration=5 standoff=0.0
G0 X3.340 Y-0.101 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=1.0 duration=200 standoff=0.0
G0 X3.985 Y-1.218 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.6 duration=5 standoff=0.0
G0 X4.630 Y-2.335 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=0.8 duration=200 standoff=0.0
G0 X2.695 Y1.016 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.6 duration=200 standoff=0.0
G0 X1.405 Y1.016 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=0.8 duration=5 standoff=0.0
G0 X2.050 Y-0.101 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=0.8 duration=200 standoff=0.0
G0 X2.695 Y-1.218 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=0.6 duration=200 standoff=0.0
G0 X1.405 Y-1.218 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=0.6 duration=5 standoff=0.0
G0 X0.760 Y-0.101 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
