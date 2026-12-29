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
G0 X8.269 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=200 standoff=0.0
G0 X3.389 Y3.069 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.6 duration=5 standoff=0.0
G0 X4.245 Y3.489 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=200 standoff=0.0
G0 X5.446 Y3.082 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=200 standoff=0.0
G0 X5.824 Y2.119 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.6 duration=200 standoff=0.0
G0 X4.639 Y2.476 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=1.0 duration=200 standoff=0.0
G0 X2.958 Y2.125 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.8 duration=200 standoff=0.0
G0 X4.907 Y1.418 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=1.0 duration=200 standoff=0.0
G0 X5.951 Y0.957 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.8 duration=200 standoff=0.0
G0 X3.727 Y1.018 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.6 duration=5 standoff=0.0
G0 X1.068 Y1.281 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=1.0 duration=5 standoff=0.0
G0 X2.072 Y1.000 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.8 duration=200 standoff=0.0
G0 X4.587 Y0.346 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.6 duration=200 standoff=0.0
G0 X6.581 Y-0.163 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.6 duration=5 standoff=0.0
G0 X7.728 Y-0.155 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=1.0 duration=5 standoff=0.0
G0 X5.528 Y-0.225 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.6 duration=5 standoff=0.0
G0 X3.121 Y0.210 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.8 duration=5 standoff=0.0
G0 X0.834 Y0.283 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.6 duration=5 standoff=0.0
G0 X1.537 Y-0.443 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=1.0 duration=5 standoff=0.0
G0 X4.058 Y-0.659 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.8 duration=5 standoff=0.0
G0 X5.142 Y-1.274 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.6 duration=5 standoff=0.0
G0 X6.505 Y-1.071 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.8 duration=5 standoff=0.0
G0 X4.273 Y-1.959 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
