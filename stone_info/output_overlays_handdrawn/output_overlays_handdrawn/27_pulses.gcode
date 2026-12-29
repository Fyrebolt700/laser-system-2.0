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
G0 X6.381 Y-0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=200 standoff=0.0
G0 X1.718 Y1.614 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=1.0 duration=200 standoff=0.0
G0 X2.948 Y1.242 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=200 standoff=0.0
G0 X2.011 Y0.917 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=5 standoff=0.0
G0 X1.322 Y1.104 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.6 duration=200 standoff=0.0
G0 X3.614 Y0.911 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.8 duration=200 standoff=0.0
G0 X1.440 Y0.203 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.6 duration=5 standoff=0.0
G0 X0.467 Y0.361 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=1.0 duration=5 standoff=0.0
G0 X2.229 Y0.183 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=1.0 duration=5 standoff=0.0
G0 X3.081 Y0.034 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.8 duration=200 standoff=0.0
G0 X3.912 Y0.292 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=1.0 duration=200 standoff=0.0
G0 X5.562 Y-0.191 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.8 duration=200 standoff=0.0
G0 X0.675 Y-0.303 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=1.0 duration=5 standoff=0.0
G0 X1.241 Y-0.977 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.6 duration=200 standoff=0.0
G0 X1.872 Y-0.595 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=5 standoff=0.0
G0 X2.589 Y-0.862 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=1.0 duration=200 standoff=0.0
G0 X3.656 Y-0.595 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.6 duration=5 standoff=0.0
G0 X4.491 Y-0.656 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.6 duration=5 standoff=0.0
G0 X2.041 Y-1.244 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.6 duration=200 standoff=0.0
G0 X4.061 Y-1.494 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.8 duration=5 standoff=0.0
G0 X2.672 Y-1.639 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.8 duration=5 standoff=0.0
G0 X1.653 Y-1.798 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=5 standoff=0.0
G0 X4.278 Y-2.124 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=0.8 duration=5 standoff=0.0
G0 X2.261 Y-2.431 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.6 duration=200 standoff=0.0
G0 X4.485 Y-2.771 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
