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
G0 X11.659 Y0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=200 standoff=0.0
G0 X9.877 Y2.568 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=5 standoff=0.0
G0 X10.282 Y1.866 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=200 standoff=0.0
G0 X9.877 Y1.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=1.0 duration=5 standoff=0.0
G0 X9.472 Y1.866 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=1.0 duration=200 standoff=0.0
G0 X9.067 Y2.568 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.6 duration=5 standoff=0.0
G0 X10.282 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.8 duration=200 standoff=0.0
G0 X10.687 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.8 duration=5 standoff=0.0
G0 X11.092 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.6 duration=5 standoff=0.0
G0 X10.282 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.6 duration=200 standoff=0.0
G0 X9.877 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=1.0 duration=5 standoff=0.0
G0 X9.472 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=1.0 duration=200 standoff=0.0
G0 X9.067 Y1.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.8 duration=5 standoff=0.0
G0 X8.662 Y1.866 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.8 duration=200 standoff=0.0
G0 X8.257 Y2.568 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=200 standoff=0.0
G0 X9.877 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=1.0 duration=5 standoff=0.0
G0 X9.472 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=1.0 duration=200 standoff=0.0
G0 X9.067 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.8 duration=5 standoff=0.0
G0 X8.662 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.8 duration=200 standoff=0.0
G0 X8.257 Y1.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.6 duration=5 standoff=0.0
G0 X7.852 Y1.866 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=1.0 duration=5 standoff=0.0
G0 X7.042 Y1.866 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=200 standoff=0.0
G0 X7.447 Y1.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=0.6 duration=5 standoff=0.0
G0 X7.852 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=1.0 duration=200 standoff=0.0
G0 X9.067 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=0.8 duration=5 standoff=0.0
G0 X8.662 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.8 duration=200 standoff=0.0
G0 X8.257 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=1.0 duration=200 standoff=0.0
G0 X6.637 Y1.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=1.0 duration=5 standoff=0.0
G0 X7.042 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=0.6 duration=200 standoff=0.0
G0 X7.447 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=0.6 duration=5 standoff=0.0
G0 X7.852 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=0.8 duration=200 standoff=0.0
G0 X8.257 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=0.8 duration=200 standoff=0.0
G0 X5.827 Y1.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 33: energy=0.8 duration=5 standoff=0.0
G0 X6.232 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 34: energy=1.0 duration=200 standoff=0.0
G0 X6.637 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 35: energy=1.0 duration=5 standoff=0.0
G0 X7.042 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 36: energy=0.6 duration=200 standoff=0.0
G0 X7.447 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 37: energy=0.6 duration=5 standoff=0.0
G0 X7.852 Y-2.343 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 38: energy=0.6 duration=5 standoff=0.0
G0 X5.422 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 39: energy=0.6 duration=200 standoff=0.0
G0 X5.017 Y1.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 40: energy=0.8 duration=200 standoff=0.0
G0 X5.827 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 41: energy=0.8 duration=5 standoff=0.0
G0 X6.232 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 42: energy=1.0 duration=200 standoff=0.0
G0 X6.637 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 43: energy=1.0 duration=5 standoff=0.0
G0 X7.042 Y-2.343 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 44: energy=0.8 duration=200 standoff=0.0
G0 X5.827 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 45: energy=0.6 duration=5 standoff=0.0
G0 X5.422 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 46: energy=0.6 duration=200 standoff=0.0
G0 X5.017 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 47: energy=1.0 duration=5 standoff=0.0
G0 X4.612 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 48: energy=0.8 duration=5 standoff=0.0
G0 X6.232 Y-2.343 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 49: energy=1.0 duration=200 standoff=0.0
G0 X6.637 Y-3.044 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 50: energy=0.8 duration=200 standoff=0.0
G0 X5.827 Y-3.044 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 51: energy=0.6 duration=5 standoff=0.0
G0 X5.422 Y-2.343 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 52: energy=0.6 duration=200 standoff=0.0
G0 X5.017 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 53: energy=1.0 duration=5 standoff=0.0
G0 X4.612 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 54: energy=1.0 duration=200 standoff=0.0
G0 X4.207 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 55: energy=0.8 duration=5 standoff=0.0
G0 X3.802 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 56: energy=0.8 duration=200 standoff=0.0
G0 X3.397 Y1.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 57: energy=0.6 duration=200 standoff=0.0
G0 X2.587 Y1.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 58: energy=0.6 duration=5 standoff=0.0
G0 X2.992 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 59: energy=0.8 duration=200 standoff=0.0
G0 X3.397 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 60: energy=0.6 duration=5 standoff=0.0
G0 X5.422 Y-3.746 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 61: energy=0.6 duration=200 standoff=0.0
G0 X5.017 Y-3.044 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 62: energy=1.0 duration=5 standoff=0.0
G0 X4.612 Y-2.343 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 63: energy=1.0 duration=200 standoff=0.0
G0 X4.207 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 64: energy=0.8 duration=5 standoff=0.0
G0 X3.802 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 65: energy=1.0 duration=200 standoff=0.0
G0 X1.777 Y1.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 66: energy=1.0 duration=5 standoff=0.0
G0 X2.182 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 67: energy=0.6 duration=200 standoff=0.0
G0 X2.587 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 68: energy=0.6 duration=5 standoff=0.0
G0 X2.992 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 69: energy=0.8 duration=200 standoff=0.0
G0 X3.397 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 70: energy=0.8 duration=5 standoff=0.0
G0 X3.802 Y-2.343 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 71: energy=1.0 duration=200 standoff=0.0
G0 X4.207 Y-3.044 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 72: energy=0.8 duration=5 standoff=0.0
G0 X1.372 Y0.463 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 73: energy=1.0 duration=200 standoff=0.0
G0 X1.777 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 74: energy=1.0 duration=5 standoff=0.0
G0 X2.182 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 75: energy=0.6 duration=200 standoff=0.0
G0 X2.587 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 76: energy=0.6 duration=5 standoff=0.0
G0 X2.992 Y-2.343 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 77: energy=0.8 duration=200 standoff=0.0
G0 X3.397 Y-3.044 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 78: energy=0.8 duration=5 standoff=0.0
G0 X1.372 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 79: energy=0.8 duration=200 standoff=0.0
G0 X0.967 Y-0.238 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 80: energy=1.0 duration=200 standoff=0.0
G0 X1.777 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 81: energy=0.8 duration=5 standoff=0.0
G0 X1.372 Y-2.343 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 82: energy=0.8 duration=200 standoff=0.0
G0 X0.967 Y-1.641 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 83: energy=0.6 duration=5 standoff=0.0
G0 X0.562 Y-0.940 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
