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
G0 X11.986 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.8 duration=200 standoff=0.0
G0 X0.828 Y-0.247 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=5 standoff=0.0
G0 X1.143 Y0.714 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=1.0 duration=5 standoff=0.0
G0 X1.691 Y2.686 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=200 standoff=0.0
G0 X1.908 Y1.771 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.8 duration=5 standoff=0.0
G0 X1.985 Y0.826 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.6 duration=200 standoff=0.0
G0 X1.623 Y-0.254 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=1.0 duration=200 standoff=0.0
G0 X1.459 Y-1.123 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.6 duration=200 standoff=0.0
G0 X2.282 Y-0.917 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.6 duration=200 standoff=0.0
G0 X2.410 Y0.067 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.6 duration=200 standoff=0.0
G0 X2.650 Y1.982 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=200 standoff=0.0
G0 X2.610 Y2.713 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.8 duration=5 standoff=0.0
G0 X2.720 Y3.536 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.6 duration=5 standoff=0.0
G0 X3.467 Y3.293 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.6 duration=5 standoff=0.0
G0 X3.355 Y2.516 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.8 duration=5 standoff=0.0
G0 X2.991 Y1.264 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.6 duration=5 standoff=0.0
G0 X3.071 Y0.445 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.6 duration=200 standoff=0.0
G0 X2.677 Y-1.581 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.6 duration=200 standoff=0.0
G0 X2.784 Y-2.350 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.8 duration=200 standoff=0.0
G0 X2.978 Y-0.490 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=1.0 duration=200 standoff=0.0
G0 X3.767 Y1.786 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.6 duration=5 standoff=0.0
G0 X4.030 Y4.276 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.8 duration=5 standoff=0.0
G0 X4.165 Y2.651 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=0.8 duration=200 standoff=0.0
G0 X3.861 Y0.729 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.6 duration=200 standoff=0.0
G0 X3.892 Y-0.598 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=0.6 duration=200 standoff=0.0
G0 X3.376 Y-1.788 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.8 duration=200 standoff=0.0
G0 X3.613 Y-2.534 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=0.6 duration=5 standoff=0.0
G0 X4.097 Y-3.213 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.8 duration=200 standoff=0.0
G0 X4.082 Y-1.409 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=1.0 duration=200 standoff=0.0
G0 X4.790 Y2.003 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=0.8 duration=5 standoff=0.0
G0 X4.775 Y3.536 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=0.8 duration=200 standoff=0.0
G0 X5.049 Y4.522 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=0.6 duration=200 standoff=0.0
G0 X5.877 Y4.220 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 33: energy=0.6 duration=5 standoff=0.0
G0 X5.622 Y3.511 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 34: energy=0.8 duration=200 standoff=0.0
G0 X5.404 Y2.751 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 35: energy=1.0 duration=200 standoff=0.0
G0 X4.811 Y0.560 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 36: energy=0.6 duration=200 standoff=0.0
G0 X4.607 Y-0.818 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 37: energy=0.8 duration=5 standoff=0.0
G0 X4.451 Y-2.394 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 38: energy=0.6 duration=200 standoff=0.0
G0 X4.616 Y-3.734 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 39: energy=0.8 duration=200 standoff=0.0
G0 X5.165 Y-2.994 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 40: energy=0.8 duration=5 standoff=0.0
G0 X5.240 Y-2.065 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 41: energy=0.6 duration=5 standoff=0.0
G0 X5.239 Y-0.181 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 42: energy=0.6 duration=5 standoff=0.0
G0 X5.954 Y1.437 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 43: energy=0.6 duration=200 standoff=0.0
G0 X6.606 Y5.601 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 44: energy=0.6 duration=5 standoff=0.0
G0 X6.749 Y4.563 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 45: energy=1.0 duration=200 standoff=0.0
G0 X6.901 Y3.686 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 46: energy=1.0 duration=200 standoff=0.0
G0 X6.323 Y2.670 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 47: energy=1.0 duration=5 standoff=0.0
G0 X5.980 Y0.247 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 48: energy=1.0 duration=200 standoff=0.0
G0 X5.578 Y-1.180 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 49: energy=1.0 duration=200 standoff=0.0
G0 X5.449 Y-3.892 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 50: energy=0.6 duration=5 standoff=0.0
G0 X6.303 Y-2.741 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 51: energy=0.6 duration=200 standoff=0.0
G0 X6.026 Y-2.015 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 52: energy=0.8 duration=5 standoff=0.0
G0 X6.746 Y-0.479 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 53: energy=0.6 duration=200 standoff=0.0
G0 X6.908 Y0.326 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 54: energy=0.6 duration=200 standoff=0.0
G0 X6.558 Y0.992 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 55: energy=1.0 duration=200 standoff=0.0
G0 X7.271 Y2.493 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 56: energy=0.6 duration=5 standoff=0.0
G0 X7.496 Y4.537 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 57: energy=0.6 duration=200 standoff=0.0
G0 X7.735 Y3.746 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 58: energy=1.0 duration=5 standoff=0.0
G0 X7.192 Y1.537 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 59: energy=1.0 duration=5 standoff=0.0
G0 X6.723 Y-1.535 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 60: energy=1.0 duration=5 standoff=0.0
G0 X6.357 Y-3.610 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 61: energy=0.6 duration=200 standoff=0.0
G0 X7.188 Y-3.188 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 62: energy=1.0 duration=5 standoff=0.0
G0 X7.228 Y-2.353 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 63: energy=0.6 duration=5 standoff=0.0
G0 X7.690 Y-0.194 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 64: energy=0.6 duration=5 standoff=0.0
G0 X7.695 Y0.756 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 65: energy=1.0 duration=200 standoff=0.0
G0 X8.191 Y1.551 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 66: energy=1.0 duration=5 standoff=0.0
G0 X8.289 Y3.110 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 67: energy=0.8 duration=5 standoff=0.0
G0 X8.279 Y4.343 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 68: energy=0.6 duration=5 standoff=0.0
G0 X8.347 Y0.321 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 69: energy=0.8 duration=5 standoff=0.0
G0 X7.784 Y-1.034 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 70: energy=0.8 duration=200 standoff=0.0
G0 X8.059 Y-1.985 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 71: energy=0.8 duration=200 standoff=0.0
G0 X8.921 Y0.939 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 72: energy=0.8 duration=200 standoff=0.0
G0 X9.077 Y2.516 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 73: energy=0.6 duration=200 standoff=0.0
G0 X9.353 Y1.736 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 74: energy=1.0 duration=5 standoff=0.0
G0 X9.024 Y-0.228 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 75: energy=0.8 duration=5 standoff=0.0
G0 X8.885 Y-1.381 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 76: energy=1.0 duration=5 standoff=0.0
G0 X10.077 Y0.003 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 77: energy=1.0 duration=5 standoff=0.0
G0 X10.087 Y1.142 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 78: energy=0.8 duration=200 standoff=0.0
G0 X11.119 Y0.173 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
