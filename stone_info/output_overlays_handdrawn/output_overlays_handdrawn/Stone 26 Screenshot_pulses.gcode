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
G0 X10.137 Y0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=5 standoff=0.0
G0 X9.587 Y-0.024 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=200 standoff=0.0
G0 X9.053 Y-0.355 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.8 duration=200 standoff=0.0
G0 X8.963 Y0.353 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.8 duration=5 standoff=0.0
G0 X8.231 Y0.814 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=1.0 duration=5 standoff=0.0
G0 X8.325 Y-0.370 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.6 duration=5 standoff=0.0
G0 X7.894 Y0.217 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.6 duration=5 standoff=0.0
G0 X7.428 Y0.811 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.8 duration=5 standoff=0.0
G0 X7.774 Y-1.030 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.6 duration=200 standoff=0.0
G0 X7.213 Y0.023 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.6 duration=200 standoff=0.0
G0 X6.727 Y1.518 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.8 duration=5 standoff=0.0
G0 X6.675 Y0.742 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.6 duration=5 standoff=0.0
G0 X7.040 Y-1.143 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=1.0 duration=200 standoff=0.0
G0 X6.523 Y-0.228 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.6 duration=5 standoff=0.0
G0 X6.045 Y1.388 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.8 duration=200 standoff=0.0
G0 X5.739 Y1.984 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.6 duration=200 standoff=0.0
G0 X5.144 Y2.465 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.8 duration=5 standoff=0.0
G0 X5.839 Y0.229 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.6 duration=5 standoff=0.0
G0 X6.369 Y-1.191 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.8 duration=200 standoff=0.0
G0 X6.691 Y-2.148 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=1.0 duration=5 standoff=0.0
G0 X5.852 Y-1.858 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=1.0 duration=5 standoff=0.0
G0 X5.769 Y-0.719 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=5 standoff=0.0
G0 X5.155 Y1.633 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=0.6 duration=200 standoff=0.0
G0 X4.763 Y3.073 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.8 duration=200 standoff=0.0
G0 X4.422 Y2.491 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=0.8 duration=5 standoff=0.0
G0 X4.968 Y0.979 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.6 duration=200 standoff=0.0
G0 X5.147 Y0.200 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=0.6 duration=200 standoff=0.0
G0 X5.081 Y-0.430 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.6 duration=200 standoff=0.0
G0 X5.973 Y-2.598 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=1.0 duration=200 standoff=0.0
G0 X5.290 Y-2.904 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=1.0 duration=5 standoff=0.0
G0 X5.023 Y-1.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=0.6 duration=5 standoff=0.0
G0 X4.562 Y-0.057 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=1.0 duration=200 standoff=0.0
G0 X4.380 Y1.494 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 33: energy=0.8 duration=200 standoff=0.0
G0 X4.041 Y3.218 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 34: energy=0.8 duration=5 standoff=0.0
G0 X3.622 Y2.631 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 35: energy=1.0 duration=5 standoff=0.0
G0 X4.161 Y0.657 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 36: energy=1.0 duration=5 standoff=0.0
G0 X4.547 Y-3.257 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 37: energy=0.8 duration=200 standoff=0.0
G0 X4.603 Y-2.344 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 38: energy=0.6 duration=5 standoff=0.0
G0 X4.379 Y-1.575 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 39: energy=1.0 duration=200 standoff=0.0
G0 X4.110 Y-0.819 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 40: energy=0.8 duration=200 standoff=0.0
G0 X3.383 Y1.202 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 41: energy=1.0 duration=5 standoff=0.0
G0 X3.199 Y1.996 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 42: energy=0.6 duration=5 standoff=0.0
G0 X3.271 Y0.504 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 43: energy=0.6 duration=200 standoff=0.0
G0 X3.531 Y-0.310 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 44: energy=0.8 duration=5 standoff=0.0
G0 X3.683 Y-1.558 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 45: energy=0.6 duration=200 standoff=0.0
G0 X3.984 Y-3.746 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 46: energy=0.8 duration=200 standoff=0.0
G0 X3.701 Y-2.603 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 47: energy=0.8 duration=200 standoff=0.0
G0 X2.549 Y1.564 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 48: energy=0.6 duration=5 standoff=0.0
G0 X2.298 Y0.791 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 49: energy=0.8 duration=5 standoff=0.0
G0 X2.815 Y-0.092 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 50: energy=0.8 duration=5 standoff=0.0
G0 X3.034 Y-1.267 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 51: energy=0.6 duration=200 standoff=0.0
G0 X3.239 Y-2.112 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 52: energy=0.6 duration=200 standoff=0.0
G0 X2.945 Y-3.452 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 53: energy=0.6 duration=5 standoff=0.0
G0 X2.828 Y-2.577 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 54: energy=1.0 duration=5 standoff=0.0
G0 X2.483 Y-1.927 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 55: energy=0.8 duration=5 standoff=0.0
G0 X2.493 Y-0.780 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 56: energy=0.6 duration=200 standoff=0.0
G0 X2.094 Y0.078 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 57: energy=1.0 duration=200 standoff=0.0
G0 X1.549 Y0.858 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 58: energy=0.6 duration=5 standoff=0.0
G0 X2.973 Y-4.351 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 59: energy=0.6 duration=5 standoff=0.0
G0 X2.334 Y-3.151 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 60: energy=1.0 duration=200 standoff=0.0
G0 X1.863 Y-2.535 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 61: energy=1.0 duration=200 standoff=0.0
G0 X1.518 Y-0.423 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 62: energy=0.6 duration=200 standoff=0.0
G0 X0.910 Y1.295 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 63: energy=1.0 duration=5 standoff=0.0
G0 X0.844 Y0.149 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 64: energy=0.6 duration=5 standoff=0.0
G0 X1.524 Y-3.188 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 65: energy=1.0 duration=200 standoff=0.0
G0 X1.941 Y-3.778 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 66: energy=0.8 duration=5 standoff=0.0
G0 X0.736 Y-0.658 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
