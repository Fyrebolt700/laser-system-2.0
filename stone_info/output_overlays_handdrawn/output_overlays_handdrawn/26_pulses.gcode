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
G0 X10.167 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=5 standoff=0.0
G0 X9.015 Y0.595 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=200 standoff=0.0
G0 X9.553 Y0.125 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=1.0 duration=5 standoff=0.0
G0 X8.306 Y0.902 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.8 duration=5 standoff=0.0
G0 X8.581 Y-0.323 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.8 duration=5 standoff=0.0
G0 X7.453 Y0.907 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.8 duration=200 standoff=0.0
G0 X7.695 Y0.231 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.6 duration=5 standoff=0.0
G0 X8.104 Y-0.958 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.6 duration=200 standoff=0.0
G0 X7.486 Y-0.723 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.6 duration=200 standoff=0.0
G0 X6.987 Y1.469 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.6 duration=200 standoff=0.0
G0 X6.359 Y1.979 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=5 standoff=0.0
G0 X6.366 Y1.050 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.6 duration=200 standoff=0.0
G0 X6.581 Y0.415 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=1.0 duration=5 standoff=0.0
G0 X7.032 Y-0.150 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.8 duration=200 standoff=0.0
G0 X7.383 Y-1.482 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=200 standoff=0.0
G0 X6.805 Y-2.064 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.6 duration=5 standoff=0.0
G0 X6.762 Y-1.057 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.6 duration=5 standoff=0.0
G0 X5.204 Y2.772 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.8 duration=5 standoff=0.0
G0 X5.544 Y1.661 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.8 duration=200 standoff=0.0
G0 X5.654 Y0.854 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=1.0 duration=200 standoff=0.0
G0 X5.923 Y0.106 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.6 duration=200 standoff=0.0
G0 X6.243 Y-0.565 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=200 standoff=0.0
G0 X6.273 Y-1.496 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=0.6 duration=200 standoff=0.0
G0 X5.586 Y-0.548 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.8 duration=5 standoff=0.0
G0 X4.266 Y3.098 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=0.8 duration=5 standoff=0.0
G0 X4.587 Y2.244 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=1.0 duration=5 standoff=0.0
G0 X4.738 Y0.979 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=0.8 duration=5 standoff=0.0
G0 X5.112 Y0.163 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.6 duration=5 standoff=0.0
G0 X5.650 Y-1.183 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=0.8 duration=200 standoff=0.0
G0 X5.704 Y-2.084 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=0.6 duration=5 standoff=0.0
G0 X5.877 Y-2.738 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=1.0 duration=5 standoff=0.0
G0 X4.796 Y-0.780 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=0.8 duration=5 standoff=0.0
G0 X4.247 Y1.573 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 33: energy=1.0 duration=5 standoff=0.0
G0 X3.787 Y2.351 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 34: energy=1.0 duration=200 standoff=0.0
G0 X4.299 Y0.107 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 35: energy=0.8 duration=200 standoff=0.0
G0 X4.940 Y-1.840 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 36: energy=0.8 duration=200 standoff=0.0
G0 X4.932 Y-3.075 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 37: energy=1.0 duration=5 standoff=0.0
G0 X4.374 Y-2.379 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 38: energy=0.6 duration=5 standoff=0.0
G0 X3.470 Y0.780 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 39: energy=0.8 duration=200 standoff=0.0
G0 X3.470 Y1.591 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 40: energy=1.0 duration=200 standoff=0.0
G0 X3.576 Y-0.497 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 41: energy=1.0 duration=200 standoff=0.0
G0 X3.925 Y-1.248 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 42: energy=0.6 duration=5 standoff=0.0
G0 X4.197 Y-3.547 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 43: energy=0.6 duration=200 standoff=0.0
G0 X3.688 Y-1.947 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 44: energy=0.6 duration=5 standoff=0.0
G0 X3.195 Y-1.226 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 45: energy=1.0 duration=5 standoff=0.0
G0 X2.990 Y0.065 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 46: energy=0.6 duration=5 standoff=0.0
G0 X2.853 Y0.975 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 47: energy=0.8 duration=200 standoff=0.0
G0 X2.327 Y1.552 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 48: energy=0.8 duration=200 standoff=0.0
G0 X2.161 Y0.856 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 49: energy=0.6 duration=5 standoff=0.0
G0 X2.747 Y-0.795 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 50: energy=1.0 duration=200 standoff=0.0
G0 X2.930 Y-1.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 51: energy=1.0 duration=5 standoff=0.0
G0 X3.450 Y-2.766 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 52: energy=0.8 duration=5 standoff=0.0
G0 X3.527 Y-3.660 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 53: energy=1.0 duration=200 standoff=0.0
G0 X2.237 Y-0.277 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 54: energy=1.0 duration=200 standoff=0.0
G0 X1.468 Y0.435 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 55: energy=0.6 duration=5 standoff=0.0
G0 X2.973 Y-4.124 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 56: energy=1.0 duration=5 standoff=0.0
G0 X2.297 Y-3.101 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 57: energy=1.0 duration=200 standoff=0.0
G0 X1.996 Y-2.322 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 58: energy=0.6 duration=200 standoff=0.0
G0 X1.413 Y-0.320 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 59: energy=0.8 duration=5 standoff=0.0
G0 X1.113 Y1.121 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 60: energy=0.8 duration=5 standoff=0.0
G0 X0.635 Y0.215 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 61: energy=0.6 duration=200 standoff=0.0
G0 X0.810 Y-0.478 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 62: energy=0.6 duration=200 standoff=0.0
G0 X1.290 Y-0.941 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 63: energy=0.6 duration=5 standoff=0.0
G0 X1.471 Y-2.953 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 64: energy=0.8 duration=200 standoff=0.0
G0 X2.104 Y-3.996 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
