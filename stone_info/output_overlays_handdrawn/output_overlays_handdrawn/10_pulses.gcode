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
G0 X11.750 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=1.0 duration=200 standoff=0.0
G0 X1.079 Y0.640 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=0.8 duration=200 standoff=0.0
G0 X1.083 Y1.828 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=200 standoff=0.0
G0 X1.918 Y2.405 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=5 standoff=0.0
G0 X1.076 Y-0.424 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=1.0 duration=5 standoff=0.0
G0 X2.439 Y0.857 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.6 duration=5 standoff=0.0
G0 X2.974 Y1.910 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.8 duration=5 standoff=0.0
G0 X2.471 Y-0.570 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.6 duration=200 standoff=0.0
G0 X5.618 Y0.171 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.6 duration=5 standoff=0.0
G0 X6.941 Y0.079 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.6 duration=200 standoff=0.0
G0 X8.980 Y0.714 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.8 duration=200 standoff=0.0
G0 X8.550 Y-0.266 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.6 duration=200 standoff=0.0
G0 X7.514 Y-0.920 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.8 duration=5 standoff=0.0
G0 X10.021 Y0.352 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.6 duration=5 standoff=0.0
G0 X9.687 Y-0.622 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.8 duration=200 standoff=0.0
G0 X8.891 Y-1.325 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=0.6 duration=5 standoff=0.0
G0 X9.937 Y-1.555 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.8 duration=5 standoff=0.0
G0 X11.069 Y0.058 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
