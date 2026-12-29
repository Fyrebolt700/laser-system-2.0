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
G0 X10.877 Y0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=1.0 duration=5 standoff=0.0
G0 X1.659 Y1.798 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=5 standoff=0.0
G0 X2.156 Y1.274 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.8 duration=5 standoff=0.0
G0 X1.568 Y0.954 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=200 standoff=0.0
G0 X0.694 Y-0.185 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.8 duration=5 standoff=0.0
G0 X1.256 Y0.294 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.8 duration=200 standoff=0.0
G0 X2.846 Y1.247 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.6 duration=5 standoff=0.0
G0 X3.138 Y1.845 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.6 duration=200 standoff=0.0
G0 X2.170 Y0.492 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.6 duration=200 standoff=0.0
G0 X0.597 Y-1.034 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.6 duration=200 standoff=0.0
G0 X1.256 Y-0.874 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=1.0 duration=200 standoff=0.0
G0 X1.879 Y-0.426 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.8 duration=200 standoff=0.0
G0 X2.974 Y0.505 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=1.0 duration=5 standoff=0.0
G0 X3.913 Y1.595 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.8 duration=200 standoff=0.0
G0 X4.683 Y1.373 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.8 duration=200 standoff=0.0
G0 X3.809 Y0.589 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.8 duration=200 standoff=0.0
G0 X1.031 Y-1.605 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.6 duration=5 standoff=0.0
G0 X2.154 Y-1.142 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.6 duration=200 standoff=0.0
G0 X3.092 Y-0.321 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.6 duration=5 standoff=0.0
G0 X3.695 Y-0.148 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.8 duration=5 standoff=0.0
G0 X5.333 Y1.674 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.6 duration=5 standoff=0.0
G0 X6.118 Y1.884 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.8 duration=200 standoff=0.0
G0 X5.047 Y0.738 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=1.0 duration=5 standoff=0.0
G0 X2.945 Y-1.033 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.8 duration=5 standoff=0.0
G0 X2.488 Y-1.792 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=0.6 duration=5 standoff=0.0
G0 X3.181 Y-1.741 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.6 duration=5 standoff=0.0
G0 X3.811 Y-0.782 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=0.8 duration=5 standoff=0.0
G0 X4.531 Y-0.052 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.6 duration=200 standoff=0.0
G0 X5.223 Y0.072 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=0.8 duration=5 standoff=0.0
G0 X6.012 Y1.186 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=1.0 duration=5 standoff=0.0
G0 X7.315 Y1.770 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=0.8 duration=200 standoff=0.0
G0 X4.763 Y-0.732 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=0.6 duration=200 standoff=0.0
G0 X3.902 Y-1.826 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 33: energy=1.0 duration=200 standoff=0.0
G0 X4.608 Y-1.506 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 34: energy=0.8 duration=200 standoff=0.0
G0 X5.999 Y0.091 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 35: energy=1.0 duration=200 standoff=0.0
G0 X7.120 Y0.971 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 36: energy=0.6 duration=5 standoff=0.0
G0 X8.269 Y1.523 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 37: energy=0.6 duration=5 standoff=0.0
G0 X6.722 Y0.169 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 38: energy=1.0 duration=5 standoff=0.0
G0 X5.600 Y-0.732 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 39: energy=0.6 duration=5 standoff=0.0
G0 X5.287 Y-1.779 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 40: energy=0.6 duration=200 standoff=0.0
G0 X6.262 Y-1.118 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 41: energy=0.8 duration=5 standoff=0.0
G0 X6.749 Y-0.568 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 42: energy=0.6 duration=200 standoff=0.0
G0 X8.078 Y0.920 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 43: energy=0.8 duration=200 standoff=0.0
G0 X9.073 Y1.524 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 44: energy=1.0 duration=5 standoff=0.0
G0 X8.833 Y0.726 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 45: energy=1.0 duration=200 standoff=0.0
G0 X7.811 Y0.151 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 46: energy=0.6 duration=5 standoff=0.0
G0 X6.009 Y-1.701 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 47: energy=1.0 duration=200 standoff=0.0
G0 X6.907 Y-1.497 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 48: energy=0.8 duration=5 standoff=0.0
G0 X7.688 Y-0.787 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 49: energy=0.8 duration=200 standoff=0.0
G0 X8.562 Y-0.002 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 50: energy=0.6 duration=5 standoff=0.0
G0 X9.595 Y0.926 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 51: energy=0.8 duration=5 standoff=0.0
G0 X9.274 Y0.087 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 52: energy=0.6 duration=200 standoff=0.0
G0 X6.546 Y-2.115 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 53: energy=1.0 duration=5 standoff=0.0
G0 X7.831 Y-1.546 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 54: energy=0.6 duration=200 standoff=0.0
G0 X8.774 Y-0.636 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 55: energy=0.6 duration=200 standoff=0.0
G0 X9.947 Y0.409 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 56: energy=1.0 duration=200 standoff=0.0
G0 X10.316 Y-0.221 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 57: energy=0.8 duration=5 standoff=0.0
G0 X9.595 Y-0.608 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 58: energy=1.0 duration=200 standoff=0.0
G0 X9.135 Y-1.305 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
