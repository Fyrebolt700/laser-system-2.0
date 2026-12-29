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
G0 X5.594 Y0.000
G4 P1.0 ; this is B (+X axis)
G0 X0 Y0
; --- pulse sites (serpentine order) ---
; pulse 1: energy=0.8 duration=200 standoff=0.0
G0 X0.397 Y0.162 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 2: energy=1.0 duration=200 standoff=0.0
G0 X2.473 Y0.313 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 3: energy=0.6 duration=200 standoff=0.0
G0 X3.540 Y0.362 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 4: energy=1.0 duration=5 standoff=0.0
G0 X1.047 Y-0.301 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 5: energy=0.6 duration=200 standoff=0.0
G0 X3.130 Y-0.170 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 6: energy=0.8 duration=200 standoff=0.0
G0 X4.025 Y-0.150 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 7: energy=0.6 duration=5 standoff=0.0
G0 X4.805 Y-0.153 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 8: energy=0.8 duration=5 standoff=0.0
G0 X2.628 Y-0.646 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 9: energy=0.6 duration=5 standoff=0.0
G0 X1.950 Y-0.609 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 10: energy=0.8 duration=5 standoff=0.0
G0 X0.888 Y-1.096 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 11: energy=0.6 duration=5 standoff=0.0
G0 X1.578 Y-1.125 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 12: energy=0.6 duration=200 standoff=0.0
G0 X3.338 Y-0.765 F600
G4 P0.3 ; settle / FIRE PULSE HERE
; pulse 13: energy=0.6 duration=5 standoff=0.0
G0 X1.105 Y-1.745 F600
G4 P0.3 ; settle / FIRE PULSE HERE
G0 X0 Y0 ; return to origin
M2 ; end
