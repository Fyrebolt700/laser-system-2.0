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
G0 X8.560 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=200 standoff=0.0
G0 X5.151 Y2.073 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.8 duration=5 standoff=0.0
G0 X5.661 Y1.620 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.8 duration=5 standoff=0.0
G0 X6.354 Y-1.191 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=200 standoff=0.0
G0 X6.138 Y-0.495 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.6 duration=5 standoff=0.0
G0 X5.702 Y0.038 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.8 duration=5 standoff=0.0
G0 X5.137 Y1.139 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.8 duration=5 standoff=0.0
G0 X4.422 Y1.754 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.6 duration=200 standoff=0.0
G0 X6.852 Y-2.584 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=1.0 duration=5 standoff=0.0
G0 X5.241 Y-0.541 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=1.0 duration=5 standoff=0.0
G0 X4.768 Y0.363 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=200 standoff=0.0
G0 X4.072 Y0.814 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.8 duration=5 standoff=0.0
G0 X5.300 Y-1.309 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.6 duration=5 standoff=0.0
G0 X5.938 Y-2.738 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.8 duration=200 standoff=0.0
G0 X4.485 Y-1.190 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=5 standoff=0.0
G0 X4.086 Y-0.063 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.6 duration=200 standoff=0.0
G0 X3.254 Y0.967 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.6 duration=5 standoff=0.0
G0 X3.740 Y-0.885 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.6 duration=5 standoff=0.0
G0 X4.573 Y-2.058 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.6 duration=200 standoff=0.0
G0 X4.820 Y-2.644 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=1.0 duration=5 standoff=0.0
G0 X3.877 Y-1.764 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.8 duration=200 standoff=0.0
G0 X3.086 Y0.264 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=5 standoff=0.0
G0 X2.372 Y0.226 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=1.0 duration=200 standoff=0.0
G0 X3.028 Y-0.699 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.8 duration=200 standoff=0.0
G0 X2.884 Y-1.492 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=1.0 duration=200 standoff=0.0
G0 X2.095 Y-0.461 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.6 duration=200 standoff=0.0
G0 X2.274 Y-1.197 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=1.0 duration=200 standoff=0.0
G0 X1.360 Y-1.265 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.8 duration=200 standoff=0.0
G0 X0.758 Y-0.687 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
