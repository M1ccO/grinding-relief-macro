"""Selection validation and external shoulder classification."""

import math

import FreeCAD as App
import Part

from .models import ReliefError, ShoulderContext


ANGLE_DOT_TOLERANCE = 1.0 - 1.0e-7


def _normalized(vector, message):
    result = App.Vector(vector)
    if result.Length <= 1.0e-9:
        raise ReliefError(message)
    result.normalize()
    return result


def _radial_component(point, axis_origin, axis):
    delta = point - axis_origin
    return delta - axis * delta.dot(axis)


def _plane_outer_radius(face, center, axis):
    radii = []
    for vertex in face.Vertexes:
        radii.append(_radial_component(vertex.Point, center, axis).Length)
    for edge in face.Edges:
        curve = getattr(edge, "Curve", None)
        if isinstance(curve, Part.Circle):
            offset = _radial_component(curve.Center, center, axis).Length
            radii.append(offset + curve.Radius)
    return max(radii) if radii else 0.0


def _is_external_cylinder(face, center, axis):
    u_min, u_max, v_min, v_max = face.ParameterRange
    u = 0.5 * (u_min + u_max)
    v = 0.5 * (v_min + v_max)
    point = face.valueAt(u, v)
    normal = face.normalAt(u, v)
    radial = _radial_component(point, center, axis)
    if radial.Length <= 1.0e-9:
        raise ReliefError("Could not evaluate the cylindrical surface normal.")
    radial.normalize()
    return normal.dot(radial) > 0.0


def _plane_inner_radius(face, center, axis):
    radii = []
    for vertex in face.Vertexes:
        radii.append(_radial_component(vertex.Point, center, axis).Length)
    for edge in face.Edges:
        curve = getattr(edge, "Curve", None)
        if isinstance(curve, Part.Circle):
            offset = _radial_component(curve.Center, center, axis).Length
            radii.append(abs(offset - curve.Radius))
    return min(radii) if radii else 0.0


def _shape_for_object(target, transformed=True):
    if target is None or not hasattr(target, "Shape"):
        raise ReliefError("The selected object does not provide a Part shape.")
    if target.isDerivedFrom("App::Link"):
        raise ReliefError("Scaled or linked objects are not supported in this version.")
    if transformed:
        try:
            shape = target.getSubObject("")
        except Exception:
            shape = target.Shape.copy()
    else:
        shape = target.Shape.copy()
    if shape is None:
        raise ReliefError("The selected object has no usable shape.")
    try:
        is_null = shape.isNull()
    except Exception as exc:
        raise ReliefError("The selected object has no usable shape.") from exc
    if is_null:
        raise ReliefError("The selected object has no usable shape.")
    if len(shape.Solids) != 1:
        raise ReliefError("The selected object must contain exactly one solid.")
    return shape


def _arc_angles_deg(edge, radius):
    first = float(edge.FirstParameter)
    last = float(edge.LastParameter)
    start_deg = min(math.degrees(first), math.degrees(last))
    end_deg = max(math.degrees(first), math.degrees(last))
    extent = end_deg - start_deg
    if extent > 360.0 - 1.0e-6:
        start_deg = 0.0
        end_deg = 360.0
        extent = 360.0
    if extent < 1.0e-6:
        raise ReliefError("The selected circular edge is too short (degenerate arc).")
    return start_deg, end_deg, extent


def analyze_subobject(target, subname, transformed=True):
    """Analyze one edge without requiring FreeCADGui (useful for tests)."""
    if not subname or not subname.rsplit(".", 1)[-1].startswith("Edge"):
        raise ReliefError("Select exactly one edge.")

    source_shape = _shape_for_object(target, transformed=transformed)
    try:
        if transformed:
            edge = target.getSubObject(subname)
        else:
            edge = source_shape.getElement(subname.rsplit(".", 1)[-1])
    except Exception as exc:
        raise ReliefError("The selected edge could not be resolved.") from exc

    if edge is None or getattr(edge, "ShapeType", None) != "Edge":
        raise ReliefError("The selected subelement is not an edge.")
    curve = getattr(edge, "Curve", None)
    if not isinstance(curve, Part.Circle):
        raise ReliefError("The selected edge is not circular.")

    radius = float(curve.Radius)
    arc_start_deg, arc_end_deg, arc_extent = _arc_angles_deg(edge, radius)
    is_full_circle = arc_extent >= 360.0 - 1.0e-6

    faces = source_shape.ancestorsOfType(edge, Part.Face)
    if len(faces) != 2:
        raise ReliefError("The selected edge must join exactly two faces.")
    cylindrical = [face for face in faces if isinstance(face.Surface, Part.Cylinder)]
    planar = [face for face in faces if isinstance(face.Surface, Part.Plane)]
    if len(cylindrical) != 1 or len(planar) != 1:
        raise ReliefError(
            "The selected edge must join one cylindrical face and one planar shoulder."
        )
    cylindrical_face = cylindrical[0]
    shoulder_face = planar[0]

    center = App.Vector(curve.Center)
    axis = _normalized(curve.Axis, "The circular edge has no usable axis.")
    cylinder_axis = _normalized(
        cylindrical_face.Surface.Axis,
        "The cylindrical face has no usable axis.",
    )
    plane_axis = _normalized(
        shoulder_face.Surface.Axis,
        "The shoulder face has no usable normal.",
    )
    if abs(axis.dot(cylinder_axis)) < ANGLE_DOT_TOLERANCE:
        raise ReliefError("The circular edge and cylindrical face axes do not align.")
    if abs(axis.dot(plane_axis)) < ANGLE_DOT_TOLERANCE:
        raise ReliefError("The shoulder face is not perpendicular to the shaft axis.")
    if abs(float(cylindrical_face.Surface.Radius) - radius) > max(
        1.0e-6, radius * 1.0e-6
    ):
        raise ReliefError("The circular edge radius does not match the cylindrical face.")

    cylinder_center = App.Vector(cylindrical_face.Surface.Center)
    axis_offset = _radial_component(cylinder_center, center, axis).Length
    if axis_offset > max(1.0e-6, radius * 1.0e-6):
        raise ReliefError("The circular edge and cylindrical face are not concentric.")
    plane_offset = abs((App.Vector(shoulder_face.Surface.Position) - center).dot(axis))
    if plane_offset > max(1.0e-6, radius * 1.0e-6):
        raise ReliefError("The circular edge does not lie in the shoulder plane.")

    if not _is_external_cylinder(cylindrical_face, center, axis):
        is_internal = True
    else:
        is_internal = False

    outer_radius = _plane_outer_radius(shoulder_face, center, axis)
    inner_radius = _plane_inner_radius(shoulder_face, center, axis)
    radial_tolerance = max(1.0e-6, radius * 1.0e-6)
    if is_internal:
        if inner_radius <= radial_tolerance:
            raise ReliefError(
                "The planar face has no inner edge; "
                "this appears to be a bore end rather than a shoulder."
            )
    else:
        if outer_radius <= radius + radial_tolerance:
            raise ReliefError(
                "The planar face does not extend outside the selected radius; "
                "this appears to be a shaft end rather than a shoulder."
            )

    projection = (cylindrical_face.CenterOfMass - center).dot(axis)
    if abs(projection) <= 1.0e-7:
        projections = [
            (vertex.Point - center).dot(axis)
            for vertex in cylindrical_face.Vertexes
        ]
        if projections:
            projection = max(projections, key=abs)
    if abs(projection) <= 1.0e-7:
        raise ReliefError("Could not determine which way the shaft continues.")
    axial_direction = axis if projection > 0.0 else axis.negative()

    radial_direction = None
    for vertex in edge.Vertexes:
        candidate = _radial_component(vertex.Point, center, axis)
        if candidate.Length > 1.0e-8:
            radial_direction = candidate
            break
    if radial_direction is None:
        radial_direction = axis.cross(App.Vector(1.0, 0.0, 0.0))
        if radial_direction.Length <= 1.0e-8:
            radial_direction = axis.cross(App.Vector(0.0, 1.0, 0.0))
    radial_direction = _normalized(
        radial_direction,
        "Could not construct a radial direction for the selected edge.",
    )

    return ShoulderContext(
        target=target,
        subname=subname,
        edge=edge,
        source_shape=source_shape,
        center=center,
        axis=axis,
        axial_direction=axial_direction,
        radial_direction=radial_direction,
        radius=radius,
        cylindrical_face=cylindrical_face,
        shoulder_face=shoulder_face,
        is_full_circle=is_full_circle,
        arc_start_deg=arc_start_deg,
        arc_end_deg=arc_end_deg,
        make_full_circle=True,
        is_internal=is_internal,
    )


def analyze_selection(selection_ex=None):
    """Validate the current GUI selection and return a ShoulderContext."""
    if selection_ex is None:
        import FreeCADGui as Gui

        selection_ex = Gui.Selection.getSelectionEx()
    if len(selection_ex) != 1:
        raise ReliefError("Select exactly one circular shoulder edge.")

    selected = selection_ex[0]
    subnames = list(getattr(selected, "SubElementNames", ()) or ())
    if len(subnames) != 1:
        raise ReliefError("Select exactly one circular shoulder edge.")
    target = selected.Object
    try:
        parent = target.getParentGeoFeatureGroup()
    except Exception:
        parent = None
    if parent is not None and parent.TypeId == "PartDesign::Body":
        if parent.Tip is not target:
            raise ReliefError(
                "Select an edge on the current Tip feature of the PartDesign Body."
            )
        target = parent
    return analyze_subobject(target, subnames[0])
