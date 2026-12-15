"""Shared dimensions and ride constants.

Frame of reference is Blender's: +X is the rider's left, -Y is forward, +Z is up. Metres.
The ride loop, gear ratio and stage ring are locked together so everything loops:
  one loop (2.5 s) = 3 crank turns = 6 wheel turns = a fixed distance,
  one lap of the ring = 3 loops = 7.5 s, the film = 2 laps = 15 s.
"""
import math

WHEEL_R = 0.34
TIRE_R = 0.035
REAR_AXLE = (0.0, 0.52, 0.34)
FRONT_AXLE = (0.0, -0.58, 0.34)
WHEELBASE = REAR_AXLE[1] - FRONT_AXLE[1]
BB = (0.0, 0.10, 0.27)
CRANK_LEN = 0.17
CRANK_X = 0.085
PEDAL_X = 0.145
CHAINRING_R = 0.112
COG_R = 0.056
SEAT_CLUSTER = (0.0, -0.015, 0.72)
SEAT_POST_TOP = (0.0, -0.035, 0.80)
SADDLE = (0.0, -0.045, 0.862)
HEAD_BOTTOM = (0.0, -0.50, 0.74)
HEAD_TOP = (0.0, -0.56, 0.90)
BAR_CLAMP = (0.0, -0.60, 1.01)
GRIP_START = (0.215, -0.53, 1.065)
GRIP_END = (0.265, -0.44, 1.10)
STEER_TILT_DEG = math.degrees(math.atan2(HEAD_BOTTOM[1] - HEAD_TOP[1], HEAD_TOP[2] - HEAD_BOTTOM[2]))

FPS = 30
LOOP_SECONDS = 2.5
LOOP_FRAMES = 75            # frames 1..75 are keyed; frame 76 is frame 1 again
CRANK_TURNS = 3
CRANK_HZ = CRANK_TURNS / LOOP_SECONDS
GEAR = CHAINRING_R / COG_R
WHEEL_HZ = CRANK_HZ * GEAR
NOMINAL_SPEED = WHEEL_HZ * 2.0 * math.pi * WHEEL_R

RING_LOOPS = 3                                      # one lap of the stage ring
RING_RADIUS = RING_LOOPS * NOMINAL_SPEED * LOOP_SECONDS / (2.0 * math.pi)
