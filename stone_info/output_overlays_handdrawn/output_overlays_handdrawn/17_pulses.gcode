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
G0 X8.214 Y0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (pulse number order) ---
; pulse 1: energy=1.0 duration=200 standoff=0.0
G0 X3.071 Y1.635 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=1.0 duration=5 standoff=0.0
G0 X4.538 Y1.270 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=200 standoff=0.0
G0 X5.360 Y1.332 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=200 standoff=0.0
G0 X6.324 Y1.027 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.6 duration=200 standoff=0.0
G0 X4.053 Y0.039 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.6 duration=200 standoff=0.0
G0 X0.490 Y-0.009 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.8 duration=5 standoff=0.0
G0 X2.126 Y-0.083 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.8 duration=5 standoff=0.0
G0 X2.311 Y2.583 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.8 duration=200 standoff=0.0
G0 X4.167 Y2.452 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.8 duration=5 standoff=0.0
G0 X7.269 Y-0.696 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=1.0 duration=200 standoff=0.0
G0 X4.811 Y0.049 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.8 duration=5 standoff=0.0
G0 X3.259 Y-2.072 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.8 duration=200 standoff=0.0
G0 X7.469 Y0.030 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.6 duration=5 standoff=0.0
G0 X5.653 Y0.571 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=200 standoff=0.0
G0 X4.337 Y-0.698 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.6 duration=5 standoff=0.0
G0 X1.387 Y-0.142 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=1.0 duration=200 standoff=0.0
G0 X3.081 Y0.877 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=1.0 duration=5 standoff=0.0
G0 X1.768 Y2.091 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.6 duration=200 standoff=0.0
G0 X1.388 Y1.099 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.6 duration=200 standoff=0.0
G0 X3.164 Y2.347 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.6 duration=5 standoff=0.0
G0 X5.087 Y-0.888 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=1.0 duration=200 standoff=0.0
G0 X2.388 Y1.287 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=1.0 duration=5 standoff=0.0
G0 X1.604 Y-1.582 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.6 duration=200 standoff=0.0
G0 X3.456 Y-0.388 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=0.6 duration=200 standoff=0.0
G0 X0.845 Y0.608 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.6 duration=5 standoff=0.0
G0 X3.465 Y3.028 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=0.8 duration=200 standoff=0.0
G0 X2.682 Y-0.574 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.8 duration=200 standoff=0.0
G0 X6.227 Y-1.577 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=0.8 duration=5 standoff=0.0
G0 X7.042 Y0.627 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=0.8 duration=200 standoff=0.0
G0 X6.371 Y0.171 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=0.8 duration=5 standoff=0.0
G0 X5.873 Y-0.952 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=0.8 duration=5 standoff=0.0
G0 X3.281 Y-1.104 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 33: energy=0.8 duration=200 standoff=0.0
G0 X2.278 Y-1.209 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 34: energy=0.8 duration=200 standoff=0.0
G0 X3.801 Y0.986 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 35: energy=0.6 duration=5 standoff=0.0
G0 X3.763 Y1.817 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 36: energy=0.6 duration=200 standoff=0.0
G0 X2.770 Y0.222 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 37: energy=0.6 duration=5 standoff=0.0
G0 X4.273 Y-1.484 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 38: energy=0.6 duration=5 standoff=0.0
G0 X6.553 Y-0.520 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 39: energy=0.6 duration=5 standoff=0.0
G0 X6.777 Y-2.126 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 40: energy=1.0 duration=200 standoff=0.0
G0 X7.353 Y-1.425 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 41: energy=1.0 duration=5 standoff=0.0
G0 X5.663 Y-0.186 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 42: energy=1.0 duration=5 standoff=0.0
G0 X1.569 Y-0.834 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
