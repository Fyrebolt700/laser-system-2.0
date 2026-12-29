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
G0 X6.549 Y0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.6 duration=5 standoff=0.0
G0 X1.050 Y-0.941 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=1.0 duration=5 standoff=0.0
G0 X1.567 Y-0.381 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.8 duration=5 standoff=0.0
G0 X2.286 Y0.062 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=0.6 duration=200 standoff=0.0
G0 X2.172 Y-0.931 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.6 duration=200 standoff=0.0
G0 X2.975 Y0.188 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.8 duration=200 standoff=0.0
G0 X2.184 Y-1.791 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.8 duration=5 standoff=0.0
G0 X2.146 Y-2.583 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.6 duration=5 standoff=0.0
G0 X2.856 Y-1.429 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.8 duration=200 standoff=0.0
G0 X3.016 Y-0.725 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=1.0 duration=200 standoff=0.0
G0 X3.782 Y0.861 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=1.0 duration=200 standoff=0.0
G0 X4.068 Y1.657 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=1.0 duration=5 standoff=0.0
G0 X3.772 Y0.033 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.6 duration=5 standoff=0.0
G0 X2.943 Y-2.326 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 14: energy=0.6 duration=200 standoff=0.0
G0 X2.769 Y-2.959 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 15: energy=0.6 duration=200 standoff=0.0
G0 X3.760 Y-1.821 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 16: energy=1.0 duration=200 standoff=0.0
G0 X4.011 Y-0.855 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 17: energy=0.8 duration=200 standoff=0.0
G0 X4.862 Y0.607 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 18: energy=0.6 duration=5 standoff=0.0
G0 X4.537 Y-0.035 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 19: energy=0.8 duration=200 standoff=0.0
G0 X3.672 Y-2.553 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 20: energy=0.6 duration=200 standoff=0.0
G0 X3.398 Y-3.165 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 21: energy=0.8 duration=5 standoff=0.0
G0 X4.361 Y-2.189 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 22: energy=0.6 duration=5 standoff=0.0
G0 X4.755 Y-1.409 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 23: energy=0.8 duration=5 standoff=0.0
G0 X5.078 Y-0.495 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 24: energy=0.6 duration=200 standoff=0.0
G0 X5.360 Y0.163 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 25: energy=1.0 duration=5 standoff=0.0
G0 X4.262 Y-3.057 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 26: energy=0.6 duration=5 standoff=0.0
G0 X6.001 Y0.290 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
