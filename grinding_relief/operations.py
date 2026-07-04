"""Creation of the persistent editable Grinding Relief feature."""

import FreeCAD as App

from .feature import configure_relief_feature
from .geometry import build_cutter, validate_cut_result
from .models import ReliefError
from .selection import analyze_subobject


def apply_editable_relief(document, context, parameters, reverse=False, make_full_circle=True):
    """Create one editable feature, inside the Body when the source has one."""
    body = context.target if context.target.TypeId == "PartDesign::Body" else None
    if body is not None:
        source = body.Tip
        if source is None:
            raise ReliefError("The selected PartDesign Body has no Tip feature.")
        feature_type = "PartDesign::FeaturePython"
    else:
        source = context.target
        feature_type = "Part::FeaturePython"

    local_context = analyze_subobject(source, context.subname, transformed=False)
    local_cutter = build_cutter(
        local_context, parameters, reverse=reverse, make_full_circle=make_full_circle,
    )
    expected = validate_cut_result(local_context.source_shape, local_cutter)

    feature = None
    try:
        if body is not None:
            feature = body.newObject(feature_type, "GrindingRelief")
        else:
            feature = document.addObject(feature_type, "GrindingRelief")
        feature.Label = "Grinding Relief {} ({})".format(
            parameters.profile_type,
            parameters.preset_id,
        )
        configure_relief_feature(
            feature,
            source,
            context.subname,
            parameters,
            reverse=reverse,
            make_full_circle=make_full_circle,
            is_internal=getattr(context, "is_internal", False),
        )
        document.recompute()

        if feature.Shape.isNull() or not feature.Shape.isValid():
            raise ReliefError("The editable Grinding Relief feature is invalid.")
        volume_tolerance = max(1.0e-7, expected.Volume * 1.0e-9)
        if abs(feature.Shape.Volume - expected.Volume) > volume_tolerance:
            raise ReliefError("The editable feature differs from the validated preview.")

        if App.GuiUp:
            source.ViewObject.Visibility = False
            feature.ViewObject.Visibility = True
        return feature
    except Exception:
        if feature is not None and document.getObject(feature.Name) is not None:
            document.removeObject(feature.Name)
        if body is not None and document.getObject(source.Name) is not None:
            body.Tip = source
        document.recompute()
        raise
