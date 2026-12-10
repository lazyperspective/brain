"""Shared constants: grid, camera, sun, turtle frame."""
import numpy as np

NX, NY, NZ = 300, 300, 112
W = 20                      # water level (z of water surface plane)
WIDTH, HEIGHT = 1080, 1920
FPS, NFRAMES = 30, 150

# camera (orthographic, classic city-builder angle)
EL = np.radians(30.0)
AZ = np.radians(45.0)
F = np.array([np.cos(AZ), np.sin(AZ), 0.0])
D = np.array([np.cos(EL) * F[0], np.cos(EL) * F[1], -np.sin(EL)])
RV = np.array([np.sin(AZ), -np.cos(AZ), 0.0])
UV = np.array([np.sin(EL) * F[0], np.sin(EL) * F[1], np.cos(EL)])
SCALE = 6.6                 # pixels per voxel unit

# turtle frame
TC = np.array([150.0, 150.0])
_a = np.radians(18.0)
HD = -F[:2] * np.cos(_a) - RV[:2] * np.sin(_a)
HD /= np.linalg.norm(HD)
LV = np.array([-HD[1], HD[0]])          # +v is screen-right side of the turtle

# camera centre (world point projected to screen centre)
CW = np.array([TC[0] + 4.0 * HD[0], TC[1] + 4.0 * HD[1], W + 18.0])

# sun (golden hour, from the back-left)
_sa = np.radians(80.0)
_LH = F[:2] * np.cos(_sa) - RV[:2] * np.sin(_sa)
_se = np.radians(19.0)
L = np.array([_LH[0] * np.cos(_se), _LH[1] * np.cos(_se), np.sin(_se)])
L /= np.linalg.norm(L)


def tw(u, v):
    """turtle local (u forward toward head, v screen-right) -> world xy"""
    return TC[0] + u * HD[0] + v * LV[0], TC[1] + u * HD[1] + v * LV[1]


def project(p):
    q = np.asarray(p, float) - CW
    sx = WIDTH / 2 + SCALE * (q[..., 0] * RV[0] + q[..., 1] * RV[1] + q[..., 2] * RV[2])
    sy = HEIGHT / 2 - SCALE * (q[..., 0] * UV[0] + q[..., 1] * UV[1] + q[..., 2] * UV[2])
    return sx, sy
