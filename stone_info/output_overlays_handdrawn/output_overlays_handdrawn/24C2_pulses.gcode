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
G0 X13.182 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.8 duration=5 standoff=0.0
G0 X5.937 Y4.709 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=1.0 duration=200 standoff=0.0
G0 X7.872 Y3.591 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=200 standoff=0.0
G0 X9.162 Y3.591 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.8 duration=5 standoff=0.0
G0 X9.807 Y2.474 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=1.0 duration=5 standoff=0.0
G0 X11.097 Y2.474 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=1.0 duration=200 standoff=0.0
G0 X11.742 Y1.357 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.8 duration=200 standoff=0.0
G0 X10.452 Y1.357 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.6 duration=5 standoff=0.0
G0 X8.517 Y2.474 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=1.0 duration=5 standoff=0.0
G0 X7.227 Y2.474 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.8 duration=200 standoff=0.0
G0 X6.582 Y3.591 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=200 standoff=0.0
G0 X5.292 Y3.591 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=1.0 duration=200 standoff=0.0
G0 X4.002 Y3.591 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.8 duration=5 standoff=0.0
G0 X5.937 Y2.474 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=1.0 duration=200 standoff=0.0
G0 X7.872 Y1.357 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=200 standoff=0.0
G0 X9.162 Y1.357 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=1.0 duration=5 standoff=0.0
G0 X11.097 Y0.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.6 duration=5 standoff=0.0
G0 X12.387 Y0.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.8 duration=5 standoff=0.0
G0 X9.807 Y0.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.6 duration=5 standoff=0.0
G0 X8.517 Y0.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.8 duration=200 standoff=0.0
G0 X6.582 Y1.357 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.6 duration=200 standoff=0.0
G0 X5.292 Y1.357 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=5 standoff=0.0
G0 X4.647 Y2.474 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=1.0 duration=5 standoff=0.0
G0 X3.357 Y2.474 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.8 duration=200 standoff=0.0
G0 X2.712 Y1.357 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=1.0 duration=200 standoff=0.0
G0 X4.002 Y1.357 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.8 duration=5 standoff=0.0
G0 X5.937 Y0.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 27: energy=1.0 duration=5 standoff=0.0
G0 X7.227 Y0.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 28: energy=0.6 duration=200 standoff=0.0
G0 X9.162 Y-0.877 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 29: energy=0.8 duration=200 standoff=0.0
G0 X10.452 Y-0.877 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 30: energy=1.0 duration=5 standoff=0.0
G0 X11.097 Y-1.994 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 31: energy=0.8 duration=5 standoff=0.0
G0 X9.807 Y-1.994 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 32: energy=1.0 duration=200 standoff=0.0
G0 X7.872 Y-0.877 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 33: energy=0.8 duration=200 standoff=0.0
G0 X6.582 Y-0.877 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 34: energy=0.6 duration=5 standoff=0.0
G0 X4.647 Y0.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 35: energy=1.0 duration=5 standoff=0.0
G0 X3.357 Y0.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 36: energy=0.6 duration=200 standoff=0.0
G0 X1.422 Y1.357 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 37: energy=0.6 duration=5 standoff=0.0
G0 X0.777 Y0.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 38: energy=0.8 duration=5 standoff=0.0
G0 X2.067 Y0.240 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 39: energy=1.0 duration=200 standoff=0.0
G0 X4.002 Y-0.877 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 40: energy=0.6 duration=200 standoff=0.0
G0 X5.292 Y-0.877 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 41: energy=1.0 duration=5 standoff=0.0
G0 X7.227 Y-1.994 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 42: energy=0.6 duration=5 standoff=0.0
G0 X8.517 Y-1.994 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 43: energy=0.8 duration=200 standoff=0.0
G0 X10.452 Y-3.112 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 44: energy=0.6 duration=200 standoff=0.0
G0 X9.162 Y-3.112 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 45: energy=1.0 duration=200 standoff=0.0
G0 X7.872 Y-3.112 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 46: energy=0.8 duration=5 standoff=0.0
G0 X9.807 Y-4.229 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
