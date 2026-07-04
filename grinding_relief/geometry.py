"""Headless relief-profile and revolved-cutter construction."""

from dataclasses import dataclass
import math

import FreeCAD as App
import Part

from .models import (
    PROFILE_CUSTOM,
    PROFILE_E,
    PROFILE_F,
    PROFILE_G,
    PROFILE_H,
    ReliefError,
    ReliefWarning,
)


EPS = 1.0e-8


@dataclass
class _Boundary:
    edges: list
    start: App.Vector
    end: App.Vector
    min_x: float
    min_y: float
    computed_f: float
    computed_g: float


def _point(x, y):
    return App.Vector(float(x), float(y), 0.0)


def _line(p1, p2):
    if (p2 - p1).Length <= EPS:
        raise ReliefError("The relief profile contains a zero-length segment.")
    return Part.makeLine(p1, p2)


def _arc(center, radius, start_deg, end_deg):
    while end_deg <= start_deg:
        end_deg += 360.0
    mid_deg = 0.5 * (start_deg + end_deg)

    def at(angle_deg):
        angle = math.radians(angle_deg)
        return _point(
            center.x + radius * math.cos(angle),
            center.y + radius * math.sin(angle),
        )

    return Part.Arc(at(start_deg), at(mid_deg), at(end_deg)).toShape()


def _right_transition(radius, t1, width_f, angle_deg):
    angle = math.radians(angle_deg)
    tangent = math.tan(angle)
    if tangent <= EPS:
        raise ReliefError("Runout angle must be greater than zero.")

    center_x = (
        width_f
        - t1 / tangent
        - radius * math.tan(0.5 * angle)
    )
    center = _point(center_x, radius - t1)
    tangent_point = _point(
        center_x + radius * math.sin(angle),
        center.y - radius * math.cos(angle),
    )
    end = _point(width_f, 0.0)
    return center, tangent_point, end


def _x_transition_radius(parameters):
    radius = float(parameters.x_transition_radius)
    return radius if radius > EPS else float(parameters.radius)


def _boundary_e(parameters):
    angle = (
        parameters.runout_angle_deg
        if parameters.profile_type == PROFILE_CUSTOM
        else 15.0
    )
    transition_radius = _x_transition_radius(parameters)
    right_center, right_tangent, end = _right_transition(
        transition_radius,
        parameters.t1,
        parameters.width_f,
        angle,
    )

    left_center = _point(parameters.radius, parameters.radius - parameters.t1)
    start = _point(0.0, left_center.y)
    left_bottom = _point(left_center.x, -parameters.t1)
    right_bottom = _point(right_center.x, -parameters.t1)
    if right_bottom.x < left_bottom.x - EPS:
        raise ReliefError(
            "Width f is too small for the selected radius, depth, and runout angle."
        )

    edges = [
        _arc(left_center, parameters.radius, 180.0, 270.0),
    ]
    if right_bottom.x > left_bottom.x + EPS:
        edges.append(_line(left_bottom, right_bottom))
    edges.extend(
        [
            _arc(
                right_center,
                transition_radius,
                270.0,
                270.0 + angle,
            ),
            _line(right_tangent, end),
        ]
    )
    return _Boundary(
        edges,
        start,
        end,
        min_x=0.0,
        min_y=-parameters.t1,
        computed_f=end.x,
        computed_g=0.0,
    )


def _boundary_f(parameters):
    transition_radius = _x_transition_radius(parameters)
    right_center, right_tangent, end = _right_transition(
        transition_radius,
        parameters.t1,
        parameters.width_f,
        parameters.runout_angle_deg,
    )

    shoulder_angle_deg = parameters.shoulder_angle_deg
    left_line_angle_deg = 90.0 - shoulder_angle_deg
    left_line_angle = math.radians(left_line_angle_deg)
    left_center = _point(
        parameters.radius - parameters.t2,
        parameters.radius - parameters.t1,
    )
    left_tangent = _point(
        left_center.x - parameters.radius * math.sin(left_line_angle),
        left_center.y + parameters.radius * math.cos(left_line_angle),
    )
    if left_tangent.x >= -EPS:
        raise ReliefError(
            "Depth t2 is too small for the corner radius and Z-depth angle."
        )
    left_travel = -left_tangent.x / math.cos(left_line_angle)
    start = _point(
        0.0,
        left_tangent.y + left_travel * math.sin(left_line_angle),
    )
    left_bottom = _point(left_center.x, -parameters.t1)
    right_bottom = _point(right_center.x, -parameters.t1)
    if right_bottom.x < left_bottom.x - EPS:
        raise ReliefError(
            "Type F dimensions leave no room between the two radius transitions."
        )

    edges = [
        _line(start, left_tangent),
        _arc(
            left_center,
            parameters.radius,
            90.0 + left_line_angle_deg,
            270.0,
        ),
    ]
    if right_bottom.x > left_bottom.x + EPS:
        edges.append(_line(left_bottom, right_bottom))
    edges.extend(
        [
            _arc(
                right_center,
                transition_radius,
                270.0,
                270.0 + parameters.runout_angle_deg,
            ),
            _line(right_tangent, end),
        ]
    )
    return _Boundary(
        edges,
        start,
        end,
        min_x=-parameters.t2,
        min_y=-parameters.t1,
        computed_f=end.x,
        computed_g=start.y + parameters.t1,
    )


def _boundary_gh(parameters):
    radius = parameters.radius
    center = _point(radius - parameters.t2, radius - parameters.t1)

    runout_angle_deg = parameters.runout_angle_deg
    left_angle_deg = 90.0 - parameters.shoulder_angle_deg
    left_angle = math.radians(left_angle_deg)
    right_angle = math.radians(runout_angle_deg)

    left_tangent = _point(
        center.x - radius * math.sin(left_angle),
        center.y + radius * math.cos(left_angle),
    )
    if left_tangent.x >= -EPS:
        raise ReliefError(
            "The G/H dimensions do not place the insert nose behind the shoulder."
        )
    left_travel = -left_tangent.x / math.cos(left_angle)
    start = _point(
        0.0,
        left_tangent.y + left_travel * math.sin(left_angle),
    )

    right_tangent = _point(
        center.x + radius * math.sin(right_angle),
        center.y - radius * math.cos(right_angle),
    )
    if right_tangent.y >= -EPS:
        raise ReliefError(
            "The G/H dimensions do not place the insert nose below the shaft surface."
        )
    right_travel = -right_tangent.y / math.sin(right_angle)
    end = _point(
        right_tangent.x + right_travel * math.cos(right_angle),
        0.0,
    )

    start_radius_angle = 90.0 + left_angle_deg
    end_radius_angle = 270.0 + runout_angle_deg
    edges = [
        _line(start, left_tangent),
        _arc(
            center,
            radius,
            start_radius_angle,
            end_radius_angle,
        ),
        _line(right_tangent, end),
    ]
    return _Boundary(
        edges,
        start,
        end,
        min_x=-parameters.t2,
        min_y=-parameters.t1,
        computed_f=end.x,
        computed_g=start.y + parameters.t1,
    )


def validate_parameters(parameters):
    """Validate dimensions before profile construction."""
    values = (
        parameters.radius,
        parameters.t1,
        parameters.t2,
        parameters.width_f,
        parameters.width_g,
        parameters.runout_angle_deg,
        parameters.shoulder_angle_deg,
        parameters.x_transition_radius,
    )
    if not all(math.isfinite(float(value)) for value in values):
        raise ReliefError("All relief dimensions must be finite numbers.")
    if parameters.radius <= 0.0:
        raise ReliefError("Radius r must be greater than zero.")
    if parameters.t1 <= 0.0:
        raise ReliefError("Depth t1 must be greater than zero.")
    if parameters.radius < parameters.t1:
        raise ReliefError("Radius r must not be smaller than depth t1.")

    if parameters.profile_type == PROFILE_E:
        if _x_transition_radius(parameters) <= 0.0:
            raise ReliefError("X-transition radius must be greater than zero.")
        if parameters.width_f <= 0.0:
            raise ReliefError("Width f must be greater than zero.")
        if not 1.0 <= parameters.runout_angle_deg <= 45.0:
            raise ReliefError("Z-depth angle must be between 1 and 45 degrees.")
        if abs(parameters.shoulder_angle_deg) > EPS:
            raise ReliefError("Type E uses a zero-degree X-depth angle.")
    elif parameters.profile_type in (PROFILE_F, PROFILE_CUSTOM):
        if _x_transition_radius(parameters) <= 0.0:
            raise ReliefError("X-transition radius must be greater than zero.")
        if parameters.t2 <= 0.0:
            raise ReliefError("Depth t2 must be greater than zero.")
        if parameters.width_f <= 0.0 or parameters.width_g <= parameters.t1:
            raise ReliefError("Widths f and g are too small.")
        if not 1.0 <= parameters.shoulder_angle_deg <= 45.0:
            raise ReliefError("X-depth angle must be between 1 and 45 degrees.")
        if not 1.0 <= parameters.runout_angle_deg <= 45.0:
            raise ReliefError("Z-depth angle must be between 1 and 45 degrees.")
    elif parameters.profile_type in (PROFILE_G, PROFILE_H):
        if parameters.t2 <= 0.0:
            raise ReliefError("G/H depth t2 must be greater than zero.")
        if not 1.0 <= parameters.shoulder_angle_deg <= 45.0:
            raise ReliefError("X-depth angle must be between 1 and 45 degrees.")
        if not 1.0 <= parameters.runout_angle_deg <= 45.0:
            raise ReliefError("Z-depth angle must be between 1 and 45 degrees.")
    else:
        raise ReliefError("Unsupported relief profile: {}".format(parameters.profile_type))


def check_parameter_warnings(parameters):
    """Return non-blocking geometry advisories for parameter combinations
    that may not produce the visually expected relief profile."""

    warnings = []

    if parameters.profile_type == PROFILE_E:
        if parameters.radius - parameters.t1 < parameters.radius * 0.05:
            warnings.append(
                ReliefWarning(
                    "Corner radius R may not be fully formed at the bottom "
                    "when X depth t1 approaches R.",
                    "warning",
                )
            )
        if parameters.x_transition_radius > EPS and parameters.x_transition_radius < parameters.radius * 0.1:
            warnings.append(
                ReliefWarning(
                    "X-transition radius is very small relative to corner radius R.",
                    "info",
                )
            )

    elif parameters.profile_type in (PROFILE_F, PROFILE_CUSTOM):
        if parameters.radius - parameters.t1 < parameters.radius * 0.05:
            warnings.append(
                ReliefWarning(
                    "Corner radius R may not be fully formed at the bottom "
                    "when X depth t1 approaches R.",
                    "warning",
                )
            )
        if parameters.t2 < parameters.radius * 0.1:
            warnings.append(
                ReliefWarning(
                    "Z depth t2 is very small relative to corner radius R; "
                    "the shoulder-side entry may be minimal.",
                    "warning",
                )
            )
        if parameters.shoulder_angle_deg < 2.0:
            warnings.append(
                ReliefWarning(
                    "Z-depth angle is very small; the shoulder-side flank will be nearly vertical.",
                    "info",
                )
            )
        if parameters.runout_angle_deg < 2.0:
            warnings.append(
                ReliefWarning(
                    "X-depth angle is very small; the shaft-side runout will be nearly flat.",
                    "info",
                )
            )
        if parameters.x_transition_radius > EPS and parameters.x_transition_radius < parameters.radius * 0.1:
            warnings.append(
                ReliefWarning(
                    "X-transition radius is very small relative to corner radius R.",
                    "info",
                )
            )

    elif parameters.profile_type in (PROFILE_G, PROFILE_H):
        if parameters.radius - parameters.t1 < parameters.radius * 0.05:
            warnings.append(
                ReliefWarning(
                    "Insert nose radius R may not be fully formed at the bottom "
                    "when X depth t1 approaches R.",
                    "warning",
                )
            )
        if parameters.t2 < parameters.radius * 0.1:
            warnings.append(
                ReliefWarning(
                    "Z depth t2 is very small relative to insert nose radius R.",
                    "warning",
                )
            )

    return warnings


def _build_boundary(parameters):
    validate_parameters(parameters)
    if parameters.profile_type == PROFILE_E:
        return _boundary_e(parameters)
    if parameters.profile_type in (PROFILE_F, PROFILE_CUSTOM):
        return _boundary_f(parameters)
    return _boundary_gh(parameters)


def profile_reference_dimensions(parameters):
    """Return actual f/g extents; G/H table values are rounded references."""
    boundary = _build_boundary(parameters)
    return boundary.computed_f, boundary.computed_g


def profile_outline_points(parameters):
    """Return discretized open profile points for the GUI cue diagram."""
    boundary = _build_boundary(parameters)
    points = []
    deflection = max(0.002, parameters.radius / 30.0)
    for edge in boundary.edges:
        edge_points = edge.discretize(Deflection=deflection)
        if points and edge_points and (points[-1] - edge_points[0]).Length <= 1.0e-7:
            edge_points = edge_points[1:]
        points.extend(edge_points)
    return [(point.x, point.y) for point in points]


def build_profile(parameters):
    """Build a closed canonical X/Y wire: X axial, Y radial offset."""
    boundary = _build_boundary(parameters)
    outer_margin = max(1.0, 2.0 * parameters.radius)
    outer_y = max(boundary.start.y, boundary.end.y, 0.0) + outer_margin
    outer_end = _point(boundary.end.x, outer_y)
    outer_start = _point(boundary.start.x, outer_y)

    edges = list(boundary.edges)
    edges.extend(
        [
            _line(boundary.end, outer_end),
            _line(outer_end, outer_start),
            _line(outer_start, boundary.start),
        ]
    )
    wire = Part.Wire(edges)
    if not wire.isClosed():
        raise ReliefError("Generated relief profile is not closed.")
    return wire


def _profile_transform(context, reverse):
    axial = context.axial_direction.negative() if reverse else context.axial_direction
    radial = context.radial_direction
    if getattr(context, "is_internal", False):
        profile_y_axis = radial.negative()
    else:
        profile_y_axis = radial
    binormal = axial.cross(profile_y_axis)
    if binormal.Length <= EPS:
        raise ReliefError("Could not construct a local frame for the selected edge.")
    binormal.normalize()

    origin = context.center + radial * context.radius
    matrix = App.Matrix()
    matrix.A11, matrix.A12, matrix.A13, matrix.A14 = (
        axial.x,
        profile_y_axis.x,
        binormal.x,
        origin.x,
    )
    matrix.A21, matrix.A22, matrix.A23, matrix.A24 = (
        axial.y,
        profile_y_axis.y,
        binormal.y,
        origin.y,
    )
    matrix.A31, matrix.A32, matrix.A33, matrix.A34 = (
        axial.z,
        profile_y_axis.z,
        binormal.z,
        origin.z,
    )
    matrix.A41, matrix.A42, matrix.A43, matrix.A44 = (0.0, 0.0, 0.0, 1.0)
    return matrix


def build_cutter(context, parameters, reverse=False, make_full_circle=None):
    """Revolve the canonical profile around the selected shoulder axis.

    make_full_circle overrides context.make_full_circle when not None
    (used during feature recompute where the context is re-derived)."""
    if context.radius - parameters.t1 <= max(1.0e-5, context.radius * 1.0e-8):
        raise ReliefError("Depth t1 reaches or crosses the shaft axis.")

    wire = build_profile(parameters).copy()
    wire.transformShape(_profile_transform(context, reverse))
    face = Part.Face(wire)
    if face.isNull() or not face.isValid():
        raise ReliefError("Generated relief profile does not form a valid face.")

    use_full_circle = make_full_circle if make_full_circle is not None else context.make_full_circle
    if not use_full_circle and not context.is_full_circle:
        revolve_angle = context.arc_end_deg - context.arc_start_deg
        if revolve_angle <= 1.0:
            raise ReliefError("Arc extent is too small for a meaningful relief.")
        revolve_angle = min(revolve_angle, 360.0)
    else:
        revolve_angle = 360.0

    cutter = face.revolve(context.center, context.axis, revolve_angle)
    if cutter.isNull() or not cutter.isValid() or len(cutter.Solids) != 1:
        raise ReliefError("Generated revolved cutter is not a valid solid.")
    return cutter.removeSplitter()


def build_relief_shell(context, parameters, reverse=False, make_full_circle=None):
    """Revolve the open relief profile (no closing box) into a Shell.

    The result is just the curved relief surface as a non-solid Shell/Compound,
    suitable for an overlay preview that does not include the cutter's box.
    """
    if context.radius - parameters.t1 <= max(1.0e-5, context.radius * 1.0e-8):
        raise ReliefError("Depth t1 reaches or crosses the shaft axis.")

    boundary = _build_boundary(parameters)
    open_wire = Part.Wire(boundary.edges)
    open_wire.transformShape(_profile_transform(context, reverse))

    use_full_circle = make_full_circle if make_full_circle is not None else context.make_full_circle
    if not use_full_circle and not context.is_full_circle:
        revolve_angle = context.arc_end_deg - context.arc_start_deg
        if revolve_angle <= 1.0:
            raise ReliefError("Arc extent is too small for a meaningful relief.")
        revolve_angle = min(revolve_angle, 360.0)
    else:
        revolve_angle = 360.0

    shell = open_wire.revolve(context.center, context.axis, revolve_angle)
    if shell.isNull() or not shell.isValid():
        raise ReliefError("Generated relief shell is not valid.")
    return shell


def validate_cut_result(source_shape, cutter_shape):
    """Compute and validate the final Boolean preview shape."""
    try:
        result = source_shape.cut(cutter_shape)
    except Exception as exc:
        raise ReliefError("Boolean cut failed: {}".format(exc)) from exc

    if result.isNull() or not result.isValid():
        raise ReliefError("Boolean cut produced an invalid shape.")
    if len(result.Solids) != 1:
        raise ReliefError("Boolean cut must leave exactly one solid.")
    volume_tolerance = max(1.0e-7, source_shape.Volume * 1.0e-10)
    if source_shape.Volume - result.Volume <= volume_tolerance:
        raise ReliefError("The cutter does not remove material from the selected object.")
    return result.removeSplitter()
