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
G0 X7.586 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=5 standoff=0.0
G0 X3.223 Y-2.195 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=200 standoff=0.0
G0 X4.340 Y-2.552 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=5 standoff=0.0
G0 X5.999 Y-2.010 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=1.0 duration=5 standoff=0.0
G0 X5.294 Y-1.891 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.6 duration=200 standoff=0.0
G0 X4.589 Y-1.773 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=1.0 duration=200 standoff=0.0
G0 X3.906 Y-1.984 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.6 duration=200 standoff=0.0
G0 X2.707 Y-1.850 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.8 duration=5 standoff=0.0
G0 X3.277 Y-1.507 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=1.0 duration=5 standoff=0.0
G0 X6.118 Y-1.305 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=1.0 duration=200 standoff=0.0
G0 X4.707 Y-1.068 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=5 standoff=0.0
G0 X4.024 Y-1.279 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=1.0 duration=5 standoff=0.0
G0 X2.496 Y-1.167 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=1.0 duration=5 standoff=0.0
G0 X1.277 Y-0.586 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.8 duration=200 standoff=0.0
G0 X3.273 Y-0.797 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=200 standoff=0.0
G0 X5.391 Y-0.857 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.8 duration=5 standoff=0.0
G0 X6.690 Y-0.805 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=1.0 duration=200 standoff=0.0
G0 X5.509 Y-0.151 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.8 duration=5 standoff=0.0
G0 X4.207 Y-0.495 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.8 duration=5 standoff=0.0
G0 X3.183 Y-0.093 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.8 duration=200 standoff=0.0
G0 X0.777 Y-0.014 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.8 duration=200 standoff=0.0
G0 X4.117 Y0.209 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=200 standoff=0.0
G0 X4.804 Y-0.033 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=0.6 duration=5 standoff=0.0
G0 X6.192 Y0.060 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=1.0 duration=200 standoff=0.0
G0 X6.897 Y-0.059 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=0.6 duration=5 standoff=0.0
G0 X5.298 Y0.532 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.8 duration=200 standoff=0.0
G0 X3.092 Y0.611 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=0.8 duration=200 standoff=0.0
G0 X4.113 Y0.919 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.6 duration=5 standoff=0.0
G0 X4.783 Y0.876 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=1.0 duration=5 standoff=0.0
G0 X5.981 Y0.743 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=0.6 duration=200 standoff=0.0
G0 X5.392 Y1.148 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=0.6 duration=200 standoff=0.0
G0 X3.503 Y1.183 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=1.0 duration=200 standoff=0.0
G0 X2.444 Y1.248 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 33: energy=0.8 duration=5 standoff=0.0
G0 X1.549 Y1.668 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 34: energy=0.6 duration=5 standoff=0.0
G0 X2.849 Y1.837 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 35: energy=0.8 duration=5 standoff=0.0
G0 X2.163 Y2.070 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
