"""Verified MVP preset rows from IS 3428:2009 / DIN 509:2006-derived data."""

from dataclasses import replace

from .models import (
    PROFILE_CUSTOM,
    PROFILE_E,
    PROFILE_F,
    PROFILE_G,
    PROFILE_H,
    ReliefError,
    ReliefParameters,
)


PRESETS = (
    ReliefParameters(
        PROFILE_E,
        "E_R0_8x0_3",
        0.8,
        0.3,
        0.0,
        2.5,
        0.0,
        x_transition_radius=0.8,
    ),
    ReliefParameters(
        PROFILE_E,
        "E_R1_6x0_3",
        1.6,
        0.3,
        0.0,
        4.0,
        0.0,
        x_transition_radius=1.6,
    ),
    ReliefParameters(
        PROFILE_F,
        "F_R0_8x0_3",
        0.8,
        0.3,
        0.2,
        2.5,
        2.3,
        15.0,
        8.0,
        0.8,
    ),
    ReliefParameters(
        PROFILE_F,
        "F_R1_6x0_3",
        1.6,
        0.3,
        0.2,
        4.0,
        3.1,
        15.0,
        8.0,
        1.6,
    ),
    ReliefParameters(
        PROFILE_G, "G_R0_4x0_2", 0.4, 0.2, 0.2, 0.9, 1.1, 17.5, 17.5
    ),
    ReliefParameters(
        PROFILE_H, "H_R0_8x0_3", 0.8, 0.3, 0.05, 2.0, 1.1, 15.0, 15.0
    ),
    ReliefParameters(
        PROFILE_H, "H_R1_2x0_3", 1.2, 0.3, 0.05, 2.4, 1.5, 15.0, 15.0
    ),
)

CUSTOM_DEFAULT = ReliefParameters(
    PROFILE_CUSTOM,
    "CUSTOM",
    radius=0.8,
    t1=0.3,
    t2=0.2,
    width_f=2.5,
    width_g=2.3,
    runout_angle_deg=15.0,
    shoulder_angle_deg=8.0,
    x_transition_radius=0.8,
)

PRESET_BY_ID = {preset.preset_id: preset for preset in PRESETS}

PRESET_LABELS = {
    "E_R0_8x0_3": "E 0.8 x 0.3 - d > 18...80 mm",
    "E_R1_6x0_3": "E 1.6 x 0.3 - d > 50...80 mm",
    "F_R0_8x0_3": "F 0.8 x 0.3 - d > 18...80 mm",
    "F_R1_6x0_3": "F 1.6 x 0.3 - d > 50...80 mm",
    "G_R0_4x0_2": "G 0.4 x 0.2 - d > 3...18 mm",
    "H_R0_8x0_3": "H 0.8 x 0.3 - d > 18...80 mm",
    "H_R1_2x0_3": "H 1.2 x 0.3 - fatigue duty d > 18...50 mm",
    "CUSTOM": "Custom E-style profile",
}


def load_preset(preset_id):
    """Return a fresh immutable parameter value for a preset id."""
    if preset_id == "CUSTOM":
        return replace(CUSTOM_DEFAULT)
    try:
        return replace(PRESET_BY_ID[preset_id])
    except KeyError as exc:
        raise ReliefError("Unknown relief preset: {}".format(preset_id)) from exc
