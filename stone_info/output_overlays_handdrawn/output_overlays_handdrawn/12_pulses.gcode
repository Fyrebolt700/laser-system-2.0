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
G0 X13.745 Y0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (pulse number order) ---
; pulse 1: energy=1.0 duration=5 standoff=0.0
G0 X7.454 Y2.777 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=1.0 duration=200 standoff=0.0
G0 X8.986 Y-1.012 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=1.0 duration=200 standoff=0.0
G0 X9.142 Y-2.398 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=1.0 duration=5 standoff=0.0
G0 X11.322 Y-2.444 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=1.0 duration=5 standoff=0.0
G0 X2.738 Y-2.921 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=1.0 duration=5 standoff=0.0
G0 X1.109 Y0.613 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.6 duration=5 standoff=0.0
G0 X2.128 Y0.048 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.6 duration=5 standoff=0.0
G0 X1.420 Y-2.052 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.6 duration=200 standoff=0.0
G0 X7.201 Y-3.722 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.6 duration=200 standoff=0.0
G0 X7.917 Y-0.308 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=5 standoff=0.0
G0 X6.841 Y1.792 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.6 duration=5 standoff=0.0
G0 X11.081 Y-3.675 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.8 duration=5 standoff=0.0
G0 X11.872 Y-3.341 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.8 duration=5 standoff=0.0
G0 X11.479 Y-1.015 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.8 duration=5 standoff=0.0
G0 X9.739 Y0.131 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.8 duration=200 standoff=0.0
G0 X7.923 Y-4.411 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.8 duration=5 standoff=0.0
G0 X2.999 Y-0.739 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.8 duration=200 standoff=0.0
G0 X0.841 Y-0.280 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.6 duration=200 standoff=0.0
G0 X5.263 Y-2.552 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.6 duration=5 standoff=0.0
G0 X8.739 Y-4.308 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.6 duration=5 standoff=0.0
G0 X10.350 Y-1.376 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=200 standoff=0.0
G0 X9.908 Y1.090 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=1.0 duration=200 standoff=0.0
G0 X11.518 Y0.884 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=1.0 duration=5 standoff=0.0
G0 X9.456 Y-3.924 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=1.0 duration=200 standoff=0.0
G0 X6.700 Y-2.643 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=1.0 duration=5 standoff=0.0
G0 X4.787 Y1.326 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=0.6 duration=5 standoff=0.0
G0 X2.320 Y1.206 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.6 duration=200 standoff=0.0
G0 X8.787 Y2.149 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=0.6 duration=5 standoff=0.0
G0 X11.673 Y-0.180 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=0.6 duration=200 standoff=0.0
G0 X8.363 Y-3.418 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=1.0 duration=200 standoff=0.0
G0 X10.283 Y-2.615 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=1.0 duration=5 standoff=0.0
G0 X12.393 Y-0.548 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 33: energy=1.0 duration=200 standoff=0.0
G0 X6.636 Y2.996 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 34: energy=1.0 duration=5 standoff=0.0
G0 X5.032 Y-1.116 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 35: energy=1.0 duration=200 standoff=0.0
G0 X2.236 Y-1.734 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 36: energy=1.0 duration=200 standoff=0.0
G0 X2.188 Y-3.592 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 37: energy=1.0 duration=5 standoff=0.0
G0 X3.073 Y2.349 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 38: energy=1.0 duration=5 standoff=0.0
G0 X12.210 Y-1.746 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 39: energy=0.8 duration=200 standoff=0.0
G0 X8.631 Y0.612 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 40: energy=0.8 duration=200 standoff=0.0
G0 X5.978 Y0.970 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 41: energy=0.8 duration=5 standoff=0.0
G0 X1.453 Y1.242 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 42: energy=0.8 duration=5 standoff=0.0
G0 X5.357 Y-4.788 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 43: energy=0.6 duration=5 standoff=0.0
G0 X4.329 Y-3.969 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 44: energy=0.6 duration=200 standoff=0.0
G0 X4.571 Y0.186 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 45: energy=0.6 duration=5 standoff=0.0
G0 X1.431 Y-0.847 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 46: energy=0.6 duration=200 standoff=0.0
G0 X13.029 Y-2.071 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 47: energy=0.8 duration=200 standoff=0.0
G0 X12.636 Y-2.668 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 48: energy=0.8 duration=200 standoff=0.0
G0 X5.865 Y-3.911 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 49: energy=0.8 duration=5 standoff=0.0
G0 X3.895 Y-1.544 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 50: energy=0.8 duration=5 standoff=0.0
G0 X1.740 Y-2.975 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 51: energy=0.8 duration=5 standoff=0.0
G0 X3.887 Y-4.747 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 52: energy=0.8 duration=200 standoff=0.0
G0 X6.855 Y-0.784 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 53: energy=0.8 duration=200 standoff=0.0
G0 X7.998 Y1.600 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 54: energy=0.8 duration=5 standoff=0.0
G0 X10.290 Y-3.903 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 55: energy=0.8 duration=200 standoff=0.0
G0 X13.198 Y-1.328 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 56: energy=0.8 duration=200 standoff=0.0
G0 X9.286 Y1.499 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 57: energy=0.8 duration=5 standoff=0.0
G0 X4.557 Y2.654 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 58: energy=0.8 duration=200 standoff=0.0
G0 X3.576 Y0.948 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 59: energy=0.8 duration=5 standoff=0.0
G0 X3.877 Y-2.708 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 60: energy=0.8 duration=200 standoff=0.0
G0 X3.274 Y-4.379 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 61: energy=0.6 duration=5 standoff=0.0
G0 X6.101 Y-4.743 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 62: energy=0.6 duration=200 standoff=0.0
G0 X7.579 Y-1.796 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 63: energy=0.6 duration=5 standoff=0.0
G0 X5.836 Y-0.220 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 64: energy=0.6 duration=200 standoff=0.0
G0 X8.142 Y2.467 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 65: energy=0.6 duration=200 standoff=0.0
G0 X10.563 Y0.408 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 66: energy=0.6 duration=200 standoff=0.0
G0 X12.519 Y0.617 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 67: energy=1.0 duration=200 standoff=0.0
G0 X13.232 Y0.076 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 68: energy=1.0 duration=200 standoff=0.0
G0 X10.626 Y1.151 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 69: energy=1.0 duration=200 standoff=0.0
G0 X7.046 Y0.480 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 70: energy=1.0 duration=200 standoff=0.0
G0 X5.846 Y2.447 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 71: energy=1.0 duration=5 standoff=0.0
G0 X6.051 Y-1.680 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 72: energy=1.0 duration=5 standoff=0.0
G0 X6.834 Y-4.656 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
