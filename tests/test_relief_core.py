import math
import os
import tempfile
import unittest
from types import SimpleNamespace

import FreeCAD as App
import Part

from grinding_relief.geometry import (
    build_cutter,
    build_profile,
    profile_outline_points,
    profile_reference_dimensions,
    validate_cut_result,
)
from grinding_relief.feature import parameters_from_feature
from grinding_relief.models import PROFILE_CUSTOM, ReliefError, ReliefParameters
from grinding_relief.operations import apply_editable_relief
from grinding_relief.presets import PRESETS, load_preset
from grinding_relief.selection import analyze_selection, analyze_subobject


def stepped_shaft_shape(reverse=False):
    if reverse:
        small = Part.makeCylinder(10.0, 30.0, App.Vector(0.0, 0.0, -30.0))
        large = Part.makeCylinder(15.0, 10.0)
    else:
        small = Part.makeCylinder(10.0, 30.0)
        large = Part.makeCylinder(15.0, 10.0, App.Vector(0.0, 0.0, -10.0))
    return small.fuse(large)


def find_external_shoulder(target):
    shape = target.getSubObject("")
    errors = []
    for index, edge in enumerate(shape.Edges, 1):
        if not isinstance(getattr(edge, "Curve", None), Part.Circle):
            continue
        try:
            context = analyze_subobject(target, "Edge{}".format(index))
            if abs(context.radius - 10.0) < 1.0e-6:
                return context
        except ReliefError as exc:
            errors.append(str(exc))
    raise AssertionError("No external shoulder found. Errors: {}".format(errors))


class ReliefCoreTest(unittest.TestCase):
    counter = 0

    def setUp(self):
        type(self).counter += 1
        self.document = App.newDocument("ReliefTest{}".format(self.counter))

    def tearDown(self):
        name = self.document.Name
        if App.getDocument(name) is not None:
            App.closeDocument(name)

    def make_feature(self, shape=None):
        feature = self.document.addObject("Part::Feature", "Shaft")
        feature.Shape = shape or stepped_shaft_shape()
        self.document.recompute()
        return feature

    def test_selection_detects_external_shoulder(self):
        target = self.make_feature()
        context = find_external_shoulder(target)
        self.assertAlmostEqual(context.radius, 10.0, places=7)
        self.assertAlmostEqual(context.diameter, 20.0, places=7)
        self.assertLess(context.center.Length, 1.0e-7)
        self.assertGreater(context.axial_direction.dot(App.Vector(0, 0, 1)), 0.999999)

    def test_selection_works_on_partdesign_body(self):
        body = self.document.addObject("PartDesign::Body", "Body")
        feature = body.newObject("PartDesign::Feature", "Shaft")
        feature.Shape = stepped_shaft_shape()
        self.document.recompute()
        context = find_external_shoulder(body)
        self.assertIs(context.target, body)
        self.assertAlmostEqual(context.radius, 10.0, places=7)

    def test_gui_style_tip_selection_normalizes_to_body(self):
        body = self.document.addObject("PartDesign::Body", "Body")
        feature = body.newObject("PartDesign::Feature", "Revolution")
        feature.Shape = stepped_shaft_shape()
        self.document.recompute()
        selection = SimpleNamespace(
            Object=feature,
            SubElementNames=("Edge3",),
        )
        context = analyze_selection([selection])
        self.assertIs(context.target, body)

    def test_selection_honors_global_rotation_and_translation(self):
        target = self.make_feature()
        rotation = App.Rotation(App.Vector(1, 0, 0), 90.0)
        target.Placement = App.Placement(App.Vector(12, -5, 7), rotation)
        self.document.recompute()
        context = find_external_shoulder(target)
        expected_axis = rotation.multVec(App.Vector(0, 0, 1))
        self.assertGreater(abs(context.axis.dot(expected_axis)), 0.999999)
        self.assertLess((context.center - App.Vector(12, -5, 7)).Length, 1.0e-6)

    def test_selection_detects_reversed_shaft_direction(self):
        target = self.make_feature(stepped_shaft_shape(reverse=True))
        context = find_external_shoulder(target)
        self.assertGreater(
            context.axial_direction.dot(App.Vector(0, 0, -1)),
            0.999999,
        )

    def test_shaft_end_is_rejected(self):
        target = self.make_feature()
        with self.assertRaisesRegex(ReliefError, "shaft end"):
            analyze_subobject(target, "Edge1")

    def test_internal_bore_is_now_accepted(self):
        outer = Part.makeCylinder(20.0, 30.0)
        bore_large = Part.makeCylinder(8.0, 10.0)
        bore_small = Part.makeCylinder(5.0, 20.0, App.Vector(0, 0, 10))
        target = self.make_feature(outer.cut(bore_large.fuse(bore_small)))
        shape = target.getSubObject("")
        bore_subname = None
        for index, edge in enumerate(shape.Edges, 1):
            curve = getattr(edge, "Curve", None)
            if (
                isinstance(curve, Part.Circle)
                and abs(curve.Radius - 5.0) < 1.0e-7
                and abs(curve.Center.z - 10.0) < 1.0e-7
            ):
                bore_subname = "Edge{}".format(index)
                break
        self.assertIsNotNone(bore_subname)
        context = analyze_subobject(target, bore_subname)
        self.assertTrue(context.is_internal)
        self.assertAlmostEqual(context.radius, 5.0, places=7)
        for parameters in PRESETS:
            with self.subTest(preset=parameters.preset_id):
                cutter = build_cutter(context, parameters)
                self.assertTrue(cutter.isValid())
                self.assertEqual(len(cutter.Solids), 1)
                result = validate_cut_result(context.source_shape, cutter)
                self.assertTrue(result.isValid())
                self.assertLess(result.Volume, context.source_shape.Volume)

    def test_partial_arc_is_accepted_and_classified(self):
        small = Part.makeCylinder(10.0, 30.0)
        large = Part.makeCylinder(15.0, 10.0, App.Vector(0.0, 0.0, -10.0))
        shaft = small.fuse(large)
        box = Part.makeBox(30.0, 20.0, 50.0, App.Vector(-0.5, -10.0, -15.0))
        partial = shaft.cut(box)
        target = self.make_feature(partial)
        shape = target.getSubObject("")
        arc_context = None
        for index, edge in enumerate(shape.Edges, 1):
            curve = getattr(edge, "Curve", None)
            if not isinstance(curve, Part.Circle):
                continue
            if abs(curve.Radius - 10.0) > 1.0e-4:
                continue
            if abs(curve.Center.z) > 1.0e-4:
                continue
            try:
                ctx = analyze_subobject(target, "Edge{}".format(index))
                if not ctx.is_full_circle:
                    arc_context = ctx
                    break
            except ReliefError:
                continue
        self.assertIsNotNone(arc_context, "No shoulder arc found on partially-cut shaft at r=10, z=0.")
        self.assertFalse(arc_context.is_full_circle)
        extent = arc_context.arc_end_deg - arc_context.arc_start_deg
        self.assertGreater(extent, 30.0)
        self.assertLess(extent, 340.0)

    def test_all_presets_build_valid_profiles_and_cuts(self):
        target = self.make_feature()
        context = find_external_shoulder(target)
        for parameters in PRESETS:
            with self.subTest(preset=parameters.preset_id):
                wire = build_profile(parameters)
                self.assertTrue(wire.isClosed())
                self.assertTrue(wire.isValid())
                self.assertAlmostEqual(wire.BoundBox.YMin, -parameters.t1, places=6)

                cutter = build_cutter(context, parameters)
                self.assertTrue(cutter.isValid())
                self.assertEqual(len(cutter.Solids), 1)

                result = validate_cut_result(context.source_shape, cutter)
                self.assertTrue(result.isValid())
                self.assertEqual(len(result.Solids), 1)
                self.assertLess(result.Volume, context.source_shape.Volume)

    def test_gh_reference_breadths_match_table_rounding(self):
        for preset_id in ("G_R0_4x0_2", "H_R0_8x0_3", "H_R1_2x0_3"):
            parameters = load_preset(preset_id)
            actual_f, actual_g = profile_reference_dimensions(parameters)
            with self.subTest(preset=preset_id):
                self.assertLess(abs(actual_f - parameters.width_f), 0.051)
                self.assertLess(abs(actual_g - parameters.width_g), 0.051)
                self.assertAlmostEqual(
                    build_profile(parameters).BoundBox.XMin,
                    -parameters.t2,
                    places=6,
                )

    def test_corner_and_x_transition_radii_are_independent(self):
        parameters = ReliefParameters(
            PROFILE_CUSTOM,
            "CUSTOM",
            radius=1.2,
            t1=0.3,
            t2=0.2,
            width_f=3.0,
            width_g=2.0,
            runout_angle_deg=20.0,
            shoulder_angle_deg=10.0,
            x_transition_radius=0.35,
        )
        wire = build_profile(parameters)
        radii = [
            edge.Curve.Radius
            for edge in wire.Edges
            if isinstance(getattr(edge, "Curve", None), Part.Circle)
        ]
        self.assertEqual(len(radii), 2)
        self.assertAlmostEqual(radii[0], 1.2, places=7)
        self.assertAlmostEqual(radii[1], 0.35, places=7)

        changed_corner = parameters.modified(radius=1.6)
        changed_radii = [
            edge.Curve.Radius
            for edge in build_profile(changed_corner).Edges
            if isinstance(getattr(edge, "Curve", None), Part.Circle)
        ]
        self.assertAlmostEqual(changed_radii[0], 1.6, places=7)
        self.assertAlmostEqual(changed_radii[1], 0.35, places=7)

    def test_f_shoulder_flank_leans_in_standard_direction(self):
        points = profile_outline_points(load_preset("F_R0_8x0_3"))
        self.assertAlmostEqual(points[0][0], 0.0, places=7)
        self.assertLess(points[1][0], points[0][0])
        self.assertLess(points[1][1], points[0][1])

    def test_e_corner_is_quarter_circle_and_gh_use_one_nose_radius(self):
        e_parameters = load_preset("E_R0_8x0_3")
        e_wire = build_profile(e_parameters)
        self.assertAlmostEqual(
            e_wire.Edges[0].Length,
            0.5 * math.pi * e_parameters.radius,
            places=6,
        )
        for preset_id in ("G_R0_4x0_2", "H_R0_8x0_3"):
            wire = build_profile(load_preset(preset_id))
            radii = [
                edge.Curve.Radius
                for edge in wire.Edges
                if isinstance(getattr(edge, "Curve", None), Part.Circle)
            ]
            self.assertEqual(len(radii), 1)

    def test_custom_profile_and_reverse_build(self):
        target = self.make_feature()
        context = find_external_shoulder(target)
        parameters = ReliefParameters(
            PROFILE_CUSTOM,
            "CUSTOM",
            radius=0.8,
            t1=0.25,
            t2=0.2,
            width_f=3.0,
            width_g=2.0,
            runout_angle_deg=20.0,
            shoulder_angle_deg=12.0,
        )
        normal = build_cutter(context, parameters)
        reversed_cutter = build_cutter(context, parameters, reverse=True)
        self.assertTrue(normal.isValid())
        self.assertTrue(reversed_cutter.isValid())
        self.assertNotAlmostEqual(
            normal.BoundBox.ZMax,
            reversed_cutter.BoundBox.ZMax,
            places=5,
        )

    def test_invalid_dimensions_are_rejected(self):
        target = self.make_feature()
        context = find_external_shoulder(target)
        too_deep = ReliefParameters(
            PROFILE_CUSTOM,
            "CUSTOM",
            radius=12.0,
            t1=10.0,
            t2=0.2,
            width_f=50.0,
            width_g=2.0,
            runout_angle_deg=15.0,
            shoulder_angle_deg=8.0,
        )
        with self.assertRaisesRegex(ReliefError, "shaft axis"):
            build_cutter(context, too_deep)

        impossible_width = ReliefParameters(
            PROFILE_CUSTOM,
            "CUSTOM",
            radius=1.0,
            t1=0.5,
            t2=0.2,
            width_f=0.5,
            width_g=2.0,
            runout_angle_deg=15.0,
            shoulder_angle_deg=8.0,
        )
        with self.assertRaisesRegex(ReliefError, "no room|too small"):
            build_cutter(context, impossible_width)

    def test_non_intersecting_cutter_is_rejected(self):
        target = self.make_feature()
        context = find_external_shoulder(target)
        cutter = build_cutter(context, load_preset("E_R0_8x0_3")).copy()
        cutter.translate(App.Vector(0, 0, 100))
        with self.assertRaisesRegex(ReliefError, "does not remove"):
            validate_cut_result(context.source_shape, cutter)

    def test_reported_f_and_h_modified_values_stay_subtractive(self):
        target = self.make_feature()
        context = find_external_shoulder(target)
        cases = (
            load_preset("F_R0_8x0_3").modified(
                t1=0.5,
                runout_angle_deg=30.0,
                shoulder_angle_deg=15.5,
            ),
            load_preset("H_R1_2x0_3").modified(t2=0.2),
        )
        for parameters in cases:
            with self.subTest(profile=parameters.profile_type):
                cutter = build_cutter(context, parameters)
                result = validate_cut_result(context.source_shape, cutter)
                self.assertTrue(result.isValid())
                self.assertEqual(len(result.Solids), 1)
                outside = result.cut(context.source_shape)
                self.assertLess(outside.Volume, 1.0e-7)

    def test_editable_body_feature_recomputes_and_undoes(self):
        self.document.UndoMode = 1
        body = self.document.addObject("PartDesign::Body", "Body")
        source = body.newObject("PartDesign::Feature", "Revolution")
        source.Shape = stepped_shaft_shape()
        self.document.recompute()
        context = find_external_shoulder(body)
        parameters = load_preset("F_R0_8x0_3")

        self.document.openTransaction("Grinding Relief test")
        result = apply_editable_relief(
            self.document,
            context,
            parameters,
        )
        self.document.commitTransaction()
        self.assertEqual(result.TypeId, "PartDesign::FeaturePython")
        self.assertIs(body.Tip, result)
        self.assertIs(result.TargetEdge[0], source)
        self.assertEqual(str(result.ProfileType), "F")
        self.assertAlmostEqual(result.XDepthAngle.Value, 15.0)
        self.assertAlmostEqual(result.ZDepthAngle.Value, 8.0)
        self.assertTrue(result.Shape.isValid())
        self.assertLess(result.Shape.Volume, context.source_shape.Volume)
        self.assertIsNone(self.document.getObject("GrindingReliefCutter"))

        original_volume = result.Shape.Volume
        result.XDepthAngle = 11.0
        result.ZDepthAngle = 19.0
        self.document.recompute()
        self.assertEqual(result.ExecutionStatus, "Valid")
        self.assertNotAlmostEqual(result.Shape.Volume, original_volume, places=6)
        edited = parameters_from_feature(result)
        self.assertAlmostEqual(edited.runout_angle_deg, 11.0)
        self.assertAlmostEqual(edited.shoulder_angle_deg, 19.0)

        result_name = result.Name
        self.document.undo()
        self.document.recompute()
        self.assertIsNone(self.document.getObject(result_name))
        self.assertIsNotNone(self.document.getObject(body.Name))

    def test_step_round_trip_keeps_shoulder_detectable(self):
        source = self.make_feature()
        with tempfile.TemporaryDirectory(prefix="grinding-relief-") as folder:
            step_path = os.path.join(folder, "stepped-shaft.step")
            Part.export([source], step_path)
            imported_document = App.newDocument("ReliefImported{}".format(self.counter))
            try:
                Part.insert(step_path, imported_document.Name)
                imported_document.recompute()
                candidates = [
                    obj
                    for obj in imported_document.Objects
                    if hasattr(obj, "Shape") and not obj.Shape.isNull()
                ]
                self.assertTrue(candidates)
                context = find_external_shoulder(candidates[0])
                self.assertAlmostEqual(context.radius, 10.0, places=5)
            finally:
                App.closeDocument(imported_document.Name)

    def test_editable_feature_survives_save_reopen(self):
        with tempfile.TemporaryDirectory(prefix="grinding-relief-fcstd-") as folder:
            path = os.path.join(folder, "editable-relief.FCStd")
            document = App.newDocument("ReliefPersistence{}".format(self.counter))
            body = document.addObject("PartDesign::Body", "Body")
            source = body.newObject("PartDesign::Feature", "Revolution")
            source.Shape = stepped_shaft_shape()
            document.recompute()
            context = find_external_shoulder(body)
            feature = apply_editable_relief(
                document,
                context,
                load_preset("F_R0_8x0_3"),
            )
            document.recompute()
            initial_volume = feature.Shape.Volume
            document.saveAs(path)
            App.closeDocument(document.Name)

            reopened = App.openDocument(path)
            try:
                restored = reopened.getObject("GrindingRelief")
                self.assertIsNotNone(restored)
                self.assertEqual(restored.ExecutionStatus, "Valid")
                self.assertTrue(restored.Shape.isValid())
                restored.XDepthAngle = 12.0
                reopened.recompute()
                self.assertEqual(restored.PresetId, "MODIFIED")
                self.assertEqual(restored.ExecutionStatus, "Valid")
                self.assertNotAlmostEqual(
                    restored.Shape.Volume,
                    initial_volume,
                    places=6,
                )
            finally:
                App.closeDocument(reopened.Name)

    def test_v02_angle_properties_migrate_without_shape_flip(self):
        body = self.document.addObject("PartDesign::Body", "Body")
        source = body.newObject("PartDesign::Feature", "Revolution")
        source.Shape = stepped_shaft_shape()
        self.document.recompute()
        context = find_external_shoulder(body)
        feature = apply_editable_relief(
            self.document,
            context,
            load_preset("F_R0_8x0_3"),
        )

        feature.XDepthAngle = 8.0
        feature.ZDepthAngle = 15.0
        feature.removeProperty("XTransitionRadius")
        feature.removeProperty("SchemaVersion")
        feature.Proxy.onDocumentRestored(feature)

        self.assertAlmostEqual(feature.XDepthAngle.Value, 15.0)
        self.assertAlmostEqual(feature.ZDepthAngle.Value, 8.0)
        self.assertAlmostEqual(feature.XTransitionRadius.Value, feature.Radius.Value)
        self.assertEqual(feature.SchemaVersion, 3)


if __name__ == "__main__":
    unittest.main()
