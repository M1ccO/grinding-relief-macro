"""Persistent editable Grinding Relief FeaturePython implementation."""

import FreeCAD as App

from .geometry import (
    build_cutter,
    profile_reference_dimensions,
    validate_cut_result,
)
from .models import PROFILE_TYPES, ReliefError, ReliefParameters
from .selection import analyze_subobject


PROPERTY_GROUP = "Grinding Relief"


def _update_editor_modes(obj):
    if "WidthX" not in obj.PropertiesList:
        return
    profile_type = str(obj.ProfileType)
    obj.setEditorMode("WidthX", 1)
    obj.setEditorMode("WidthZ", 1 if profile_type in ("G", "H") else 0)
    obj.setEditorMode(
        "XTransitionRadius",
        2 if profile_type in ("G", "H") else 0,
    )


def parameters_from_feature(obj):
    transition = (
        obj.XTransitionRadius.Value
        if "XTransitionRadius" in obj.PropertiesList
        else obj.Radius.Value
    )
    return ReliefParameters(
        profile_type=str(obj.ProfileType),
        preset_id=str(obj.PresetId),
        radius=obj.Radius.Value,
        t1=obj.DepthX.Value,
        t2=obj.DepthZ.Value,
        width_f=obj.WidthZ.Value,
        width_g=obj.WidthX.Value,
        runout_angle_deg=obj.XDepthAngle.Value,
        shoulder_angle_deg=obj.ZDepthAngle.Value,
        x_transition_radius=transition,
    )


def _target_edge(obj):
    link = obj.TargetEdge
    if not link or link[0] is None:
        raise ReliefError("The relief feature has no source edge.")
    source = link[0]
    subnames = link[1]
    if isinstance(subnames, str):
        subname = subnames
    elif subnames:
        subname = subnames[0]
    else:
        raise ReliefError("The relief feature has no source edge name.")
    return source, subname


class ReliefFeatureProxy:
    """Recompute the result from the previous feature and stored parameters."""

    def __init__(self, obj=None):
        if obj is not None:
            obj.Proxy = self

    def execute(self, obj):
        source, subname = _target_edge(obj)
        try:
            context = analyze_subobject(source, subname, transformed=False)
            parameters = parameters_from_feature(obj)
            make_full = (
                bool(obj.MakeFullCircle)
                if "MakeFullCircle" in obj.PropertiesList
                else True
            )
            cutter = build_cutter(
                context,
                parameters,
                reverse=bool(obj.ReverseDirection),
                make_full_circle=make_full,
            )
            obj.Shape = validate_cut_result(context.source_shape, cutter)
            actual_f, actual_g = profile_reference_dimensions(parameters)
            self._internal_update = True
            try:
                obj.WidthX = actual_g
                if parameters.profile_type in ("G", "H"):
                    obj.WidthZ = actual_f
            finally:
                self._internal_update = False
            obj.ExecutionStatus = "Valid"
        except Exception as exc:
            obj.ExecutionStatus = str(exc)
            App.Console.PrintError(
                "Grinding Relief recompute failed: {}\n".format(exc)
            )
            raise

    def onChanged(self, obj, property_name):
        editable = {
            "ProfileType",
            "Radius",
            "DepthX",
            "DepthZ",
            "WidthX",
            "WidthZ",
            "XTransitionRadius",
            "XDepthAngle",
            "ZDepthAngle",
            "ReverseDirection",
            "MakeFullCircle",
        }
        if getattr(self, "_internal_update", False):
            return
        if property_name == "ProfileType":
            _update_editor_modes(obj)
        if (
            property_name in editable
            and "PresetId" in obj.PropertiesList
            and obj.PresetId
            and obj.PresetId != "MODIFIED"
        ):
            obj.PresetId = "MODIFIED"

    def onDocumentRestored(self, obj):
        had_make_full = "MakeFullCircle" in obj.PropertiesList
        had_transition = "XTransitionRadius" in obj.PropertiesList
        old_x_angle = obj.XDepthAngle.Value
        old_z_angle = obj.ZDepthAngle.Value
        add_relief_properties(obj)
        self._internal_update = True
        try:
            if not had_make_full:
                obj.MakeFullCircle = True
            if not had_transition:
                obj.XTransitionRadius = obj.Radius
                obj.XDepthAngle = old_z_angle
                obj.ZDepthAngle = old_x_angle
            obj.SchemaVersion = 3
        finally:
            self._internal_update = False
        _update_editor_modes(obj)

    def dumps(self):
        return None

    def loads(self, _state):
        return None


class ReliefViewProviderProxy:
    """Restore the previous Body feature when the relief is deleted in the GUI."""

    def __init__(self, view_object=None):
        if view_object is not None:
            view_object.Proxy = self

    def onDelete(self, view_object, _subelements):
        obj = view_object.Object
        try:
            source, _subname = _target_edge(obj)
            parent = obj.getParentGeoFeatureGroup()
            if parent is not None and parent.TypeId == "PartDesign::Body":
                parent.Tip = source
            source.ViewObject.Visibility = True
        except Exception as exc:
            App.Console.PrintWarning(
                "Grinding Relief could not restore its source visibility: {}\n".format(
                    exc
                )
            )
        return True

    def dumps(self):
        return None

    def loads(self, _state):
        return None


def add_relief_properties(obj):
    def add(property_type, name, description):
        if name not in obj.PropertiesList:
            obj.addProperty(property_type, name, PROPERTY_GROUP, description)

    add(
        "App::PropertyLinkSub",
        "TargetEdge",
        "Source feature and circular shoulder edge.",
    )
    add("App::PropertyEnumeration", "ProfileType", "E, F, G, H, or Custom.")
    add("App::PropertyString", "PresetId", "Preset identifier or MODIFIED.")
    add("App::PropertyLength", "Radius", "Relief radius r.")
    add("App::PropertyLength", "DepthX", "Radial/X depth t1.")
    add("App::PropertyLength", "DepthZ", "Axial/Z depth t2.")
    add("App::PropertyLength", "WidthX", "Radial/X breadth g.")
    add("App::PropertyLength", "WidthZ", "Axial/Z breadth f.")
    add(
        "App::PropertyLength",
        "XTransitionRadius",
        "Independent radius blending the X-depth floor into the shaft runout.",
    )
    add(
        "App::PropertyAngle",
        "XDepthAngle",
        "Shaft-side runout angle associated with radial/X depth t1.",
    )
    add(
        "App::PropertyAngle",
        "ZDepthAngle",
        "Shoulder-side angle associated with axial/Z depth t2.",
    )
    add(
        "App::PropertyBool",
        "ReverseDirection",
        "Reverse the detected axial direction.",
    )
    add(
        "App::PropertyBool",
        "MakeFullCircle",
        "Revolve the relief around the full circumference, even when the source edge is an arc.",
    )
    add(
        "App::PropertyBool",
        "IsInternal",
        "Relief is on the inside of a bore (otherwise external on a shaft).",
    )
    add(
        "App::PropertyString",
        "StandardReference",
        "Source used for the profile definitions.",
    )
    add(
        "App::PropertyString",
        "ExecutionStatus",
        "Last recompute status.",
    )
    add(
        "App::PropertyInteger",
        "SchemaVersion",
        "Internal Grinding Relief property schema version.",
    )
    obj.setEditorMode("StandardReference", 1)
    obj.setEditorMode("ExecutionStatus", 1)
    obj.setEditorMode("SchemaVersion", 2)


def configure_relief_feature(
    obj,
    source,
    subname,
    parameters,
    reverse=False,
    make_full_circle=True,
    is_internal=False,
):
    add_relief_properties(obj)
    obj.ProfileType = list(PROFILE_TYPES)
    obj.ProfileType = parameters.profile_type
    obj.PresetId = parameters.preset_id
    obj.Radius = parameters.radius
    obj.XTransitionRadius = (
        parameters.x_transition_radius
        if parameters.x_transition_radius > 0.0
        else parameters.radius
    )
    obj.DepthX = parameters.t1
    obj.DepthZ = parameters.t2
    obj.WidthX = parameters.width_g
    obj.WidthZ = parameters.width_f
    obj.XDepthAngle = parameters.runout_angle_deg
    obj.ZDepthAngle = parameters.shoulder_angle_deg
    obj.ReverseDirection = bool(reverse)
    obj.MakeFullCircle = bool(make_full_circle)
    obj.IsInternal = bool(is_internal)
    obj.StandardReference = (
        "IS 3428:2009 / DIN 509:2006-derived; not DIN 509:2022 certified"
    )
    obj.SchemaVersion = 3
    obj.TargetEdge = (source, [subname])
    obj.Proxy = ReliefFeatureProxy()
    _update_editor_modes(obj)
    if App.GuiUp:
        obj.ViewObject.Proxy = ReliefViewProviderProxy()
    obj.touch()
