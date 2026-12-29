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
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=5 standoff=0.0
G0 X1.931 Y2.161 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.8 duration=200 standoff=0.0
G0 X2.862 Y2.563 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.8 duration=200 standoff=0.0
G0 X3.712 Y2.954 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=200 standoff=0.0
G0 X2.343 Y1.622 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=1.0 duration=200 standoff=0.0
G0 X1.520 Y1.270 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.6 duration=200 standoff=0.0
G0 X0.874 Y0.696 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=1.0 duration=5 standoff=0.0
G0 X3.091 Y1.438 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=1.0 duration=200 standoff=0.0
G0 X3.766 Y2.065 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.8 duration=200 standoff=0.0
G0 X4.118 Y1.390 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=1.0 duration=5 standoff=0.0
G0 X2.576 Y0.781 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.8 duration=5 standoff=0.0
G0 X1.734 Y0.478 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.6 duration=5 standoff=0.0
G0 X0.587 Y0.015 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.8 duration=5 standoff=0.0
G0 X1.228 Y-0.168 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.8 duration=5 standoff=0.0
G0 X5.236 Y1.250 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.8 duration=5 standoff=0.0
G0 X3.640 Y0.726 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=1.0 duration=200 standoff=0.0
G0 X1.979 Y-0.288 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.6 duration=200 standoff=0.0
G0 X1.474 Y-0.842 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.6 duration=200 standoff=0.0
G0 X2.961 Y-0.403 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.6 duration=5 standoff=0.0
G0 X3.458 Y0.064 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.8 duration=5 standoff=0.0
G0 X4.166 Y0.111 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.6 duration=200 standoff=0.0
G0 X4.969 Y0.590 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=200 standoff=0.0
G0 X5.965 Y1.023 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=0.6 duration=5 standoff=0.0
G0 X6.616 Y0.963 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.6 duration=5 standoff=0.0
G0 X2.493 Y-0.816 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=1.0 duration=200 standoff=0.0
G0 X1.763 Y-1.556 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.8 duration=200 standoff=0.0
G0 X3.555 Y-0.992 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=0.8 duration=5 standoff=0.0
G0 X4.703 Y-0.366 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.6 duration=5 standoff=0.0
G0 X5.366 Y-0.202 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=0.6 duration=5 standoff=0.0
G0 X6.054 Y0.190 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=1.0 duration=5 standoff=0.0
G0 X7.140 Y-0.104 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=0.6 duration=200 standoff=0.0
G0 X4.289 Y-1.195 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=1.0 duration=5 standoff=0.0
G0 X2.587 Y-1.534 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 33: energy=0.6 duration=5 standoff=0.0
G0 X3.898 Y-1.755 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 34: energy=0.8 duration=5 standoff=0.0
G0 X5.037 Y-1.013 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 35: energy=1.0 duration=200 standoff=0.0
G0 X6.149 Y-0.662 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 36: energy=0.6 duration=200 standoff=0.0
G0 X6.901 Y-0.802 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 37: energy=0.6 duration=200 standoff=0.0
G0 X5.929 Y-1.353 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 38: energy=0.8 duration=200 standoff=0.0
G0 X3.253 Y-2.110 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 39: energy=1.0 duration=5 standoff=0.0
G0 X6.652 Y-1.490 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 40: energy=0.6 duration=200 standoff=0.0
G0 X7.513 Y-0.926 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 41: energy=0.8 duration=200 standoff=0.0
G0 X7.411 Y-1.593 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 42: energy=0.8 duration=200 standoff=0.0
G0 X6.826 Y-2.234 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
