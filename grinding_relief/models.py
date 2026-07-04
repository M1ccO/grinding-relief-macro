"""Shared data models for relief selection and geometry."""

from dataclasses import dataclass, replace
from typing import Any, List


PROFILE_E = "E"
PROFILE_F = "F"
PROFILE_G = "G"
PROFILE_H = "H"
PROFILE_CUSTOM = "Custom"
PROFILE_TYPES = (PROFILE_E, PROFILE_F, PROFILE_G, PROFILE_H, PROFILE_CUSTOM)


class ReliefError(ValueError):
    """A user-facing validation or geometry error."""


@dataclass(frozen=True)
class ReliefParameters:
    profile_type: str
    preset_id: str
    radius: float
    t1: float
    t2: float
    width_f: float
    width_g: float
    runout_angle_deg: float = 15.0
    shoulder_angle_deg: float = 0.0
    x_transition_radius: float = 0.0

    def modified(self, **changes):
        return replace(self, preset_id="MODIFIED", **changes)


@dataclass(frozen=True)
class ShoulderContext:
    target: Any
    subname: str
    edge: Any
    source_shape: Any
    center: Any
    axis: Any
    axial_direction: Any
    radial_direction: Any
    radius: float
    cylindrical_face: Any
    shoulder_face: Any
    is_full_circle: bool = True
    arc_start_deg: float = 0.0
    arc_end_deg: float = 360.0
    make_full_circle: bool = True
    is_internal: bool = False

    @property
    def diameter(self):
        return 2.0 * self.radius

    @property
    def arc_extent_deg(self):
        return self.arc_end_deg - self.arc_start_deg


@dataclass(frozen=True)
class ReliefWarning:
    """Non-blocking geometry advisory."""
    message: str
    severity: str = "warning"  # "warning" or "info"
