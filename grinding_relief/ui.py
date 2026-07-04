"""FreeCAD Tasks-panel UI and document transaction lifecycle."""

import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

from .geometry import (
    build_cutter,
    build_relief_shell,
    check_parameter_warnings,
    profile_outline_points,
    profile_reference_dimensions,
    validate_cut_result,
)
from .models import (
    PROFILE_CUSTOM,
    PROFILE_E,
    PROFILE_F,
    PROFILE_G,
    PROFILE_H,
    ReliefError,
    ReliefParameters,
)
from .operations import apply_editable_relief
from .presets import PRESET_LABELS, PRESETS, load_preset
from .selection import analyze_selection


_ACTIVE_PANEL = None


def _message(title, text, critical=False):
    if critical:
        QtWidgets.QMessageBox.critical(Gui.getMainWindow(), title, text)
    else:
        QtWidgets.QMessageBox.warning(Gui.getMainWindow(), title, text)


class ProfileDiagramWidget(QtWidgets.QWidget):
    """Small live vector cue inspired by the standard cross-section diagrams."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._parameters = None
        self.setMinimumHeight(210)
        self.setToolTip(
            "Schematic local X/Z cross-section. The green line is the generated "
            "relief boundary; dashed lines are the original shoulder and shaft."
        )

    def set_parameters(self, parameters):
        self._parameters = parameters
        self.update()

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), self.palette().base())

        if self._parameters is None:
            painter.setPen(self.palette().mid().color())
            painter.drawText(
                self.rect(),
                QtCore.Qt.AlignmentFlag.AlignCenter,
                "Select a preset to see the X/Z relief profile.",
            )
            return

        try:
            points = profile_outline_points(self._parameters)
        except Exception as exc:
            painter.setPen(QtGui.QColor("#b42318"))
            painter.drawText(
                self.rect(),
                QtCore.Qt.AlignmentFlag.AlignCenter,
                "Profile cue unavailable:\n{}".format(exc),
            )
            return
        if len(points) < 2:
            return

        plot = QtCore.QRectF(self.rect()).adjusted(26.0, 30.0, -26.0, -44.0)
        xs = [point[0] for point in points] + [0.0]
        ys = [point[1] for point in points] + [0.0]
        x_min, x_max = min(xs), max(xs)
        y_min, y_max = min(ys), max(ys)
        x_span = max(1.0e-6, x_max - x_min)
        y_span = max(1.0e-6, y_max - y_min)
        x_pad = 0.12 * x_span
        y_pad = 0.12 * y_span
        x_min -= x_pad
        x_max += x_pad
        y_min -= y_pad
        y_max += y_pad
        scale = min(
            plot.width() / max(1.0e-6, x_max - x_min),
            plot.height() / max(1.0e-6, y_max - y_min),
        )
        draw_width = (x_max - x_min) * scale
        draw_height = (y_max - y_min) * scale
        x_offset = plot.left() + 0.5 * (plot.width() - draw_width)
        y_offset = plot.top() + 0.5 * (plot.height() - draw_height)

        def mapped(point):
            x, y = point
            return QtCore.QPointF(
                x_offset + (x - x_min) * scale,
                y_offset + (y_max - y) * scale,
            )

        axis_pen = QtGui.QPen(self.palette().mid().color())
        axis_pen.setStyle(QtCore.Qt.PenStyle.DashLine)
        axis_pen.setWidthF(1.0)
        painter.setPen(axis_pen)
        painter.drawLine(mapped((x_min, 0.0)), mapped((x_max, 0.0)))
        painter.drawLine(mapped((0.0, y_min)), mapped((0.0, y_max)))

        profile_pen = QtGui.QPen(QtGui.QColor("#24c76a"))
        profile_pen.setWidthF(2.6)
        painter.setPen(profile_pen)
        path = QtGui.QPainterPath(mapped(points[0]))
        for point in points[1:]:
            path.lineTo(mapped(point))
        painter.drawPath(path)

        point_pen = QtGui.QPen(QtGui.QColor("#17202a"))
        point_pen.setWidthF(1.0)
        painter.setPen(point_pen)
        painter.setBrush(QtGui.QColor("#17202a"))
        sample_step = max(1, len(points) // 10)
        for point in points[::sample_step]:
            painter.drawEllipse(mapped(point), 2.0, 2.0)

        painter.setPen(self.palette().text().color())
        transition_text = ""
        if self._parameters.profile_type in (PROFILE_E, PROFILE_F, PROFILE_CUSTOM):
            transition_text = "   rx={:.3g}".format(
                self._parameters.x_transition_radius
                if self._parameters.x_transition_radius > 0.0
                else self._parameters.radius
            )
        heading = "{} profile   r={:.3g}{}   t1={:.3g}   t2={:.3g}".format(
            self._parameters.profile_type,
            self._parameters.radius,
            transition_text,
            self._parameters.t1,
            self._parameters.t2,
        )
        painter.drawText(
            QtCore.QRectF(8.0, 4.0, self.width() - 16.0, 22.0),
            QtCore.Qt.AlignmentFlag.AlignCenter,
            heading,
        )
        angles = "X-depth angle {:.3g} deg     Z-depth angle {:.3g} deg".format(
            self._parameters.runout_angle_deg,
            self._parameters.shoulder_angle_deg,
        )
        painter.drawText(
            QtCore.QRectF(8.0, self.height() - 34.0, self.width() - 16.0, 26.0),
            QtCore.Qt.AlignmentFlag.AlignCenter,
            angles,
        )


class ReliefTaskPanel:
    """Interactive live-preview task panel."""

    def __init__(self, context):
        self.context = context
        self.document = context.target.Document
        self.source_visibility = bool(context.target.ViewObject.Visibility)
        self.preview = None
        self._selected_preset_id = None
        self._profile_type = None
        self._modified = False
        self._updating = False
        self._last_parameters = None
        self._last_cutter = None
        self._last_result = None

        self.form = QtWidgets.QWidget()
        self.form.setObjectName("GrindingReliefTaskPanel")
        self._build_form()

        self._timer = QtCore.QTimer(self.form)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._refresh_preview)

    def _build_form(self):
        root = QtWidgets.QVBoxLayout(self.form)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        title = QtWidgets.QLabel("<b>Grinding Relief</b>")
        title.setTextFormat(QtCore.Qt.TextFormat.RichText)
        root.addWidget(title)

        info_group = QtWidgets.QGroupBox("Selected shoulder")
        info_form = QtWidgets.QFormLayout(info_group)
        info_form.addRow("Object", QtWidgets.QLabel(self.context.target.Label))
        info_form.addRow("Edge", QtWidgets.QLabel(self.context.subname))
        info_form.addRow(
            "Diameter",
            QtWidgets.QLabel("{:.4g} mm".format(self.context.diameter)),
        )
        axis = self.context.axis
        info_form.addRow(
            "Axis",
            QtWidgets.QLabel("({:.4g}, {:.4g}, {:.4g})".format(axis.x, axis.y, axis.z)),
        )
        direction = self.context.axial_direction
        self.direction_label = QtWidgets.QLabel(
            "({:.4g}, {:.4g}, {:.4g})".format(
                direction.x,
                direction.y,
                direction.z,
            )
        )
        info_form.addRow("Detected direction", self.direction_label)

        relief_kind = QtWidgets.QLabel("Internal (bore)" if self.context.is_internal else "External (shaft)")
        info_form.addRow("Relief type", relief_kind)

        if not self.context.is_full_circle:
            arc_text = "Arc ({:.1f} deg  to {:.1f} deg)".format(
                self.context.arc_start_deg,
                self.context.arc_end_deg,
            )
            info_form.addRow("Arc extent", QtWidgets.QLabel(arc_text))
        root.addWidget(info_group)

        standard_group = QtWidgets.QGroupBox("Profile")
        standard_form = QtWidgets.QFormLayout(standard_group)
        self.preset_combo = QtWidgets.QComboBox()
        self.preset_combo.addItem("Select a preset...", None)
        for preset in PRESETS:
            self.preset_combo.addItem(
                PRESET_LABELS[preset.preset_id],
                preset.preset_id,
            )
        self.preset_combo.addItem(PRESET_LABELS["CUSTOM"], "CUSTOM")
        standard_form.addRow("Preset", self.preset_combo)
        self.profile_label = QtWidgets.QLabel("-")
        standard_form.addRow("Profile type", self.profile_label)
        self.modified_label = QtWidgets.QLabel(
            "Choose a preset to start the live preview."
        )
        self.modified_label.setWordWrap(True)
        standard_form.addRow("", self.modified_label)
        root.addWidget(standard_group)

        dimension_group = QtWidgets.QGroupBox("Dimensions")
        dimension_form = QtWidgets.QFormLayout(dimension_group)
        self.dimension_rows = {}
        self.radius_spin = self._dimension_spin()
        self.x_radius_spin = self._dimension_spin()
        self.t1_spin = self._dimension_spin()
        self.t2_spin = self._dimension_spin()
        self.f_spin = self._dimension_spin()
        self.g_spin = self._dimension_spin()
        self.x_angle_spin = self._dimension_spin(suffix=" deg", maximum=45.0)
        self.z_angle_spin = self._dimension_spin(suffix=" deg", maximum=45.0)
        self.x_angle_spin.setMinimum(1.0)
        self.z_angle_spin.setMinimum(0.0)
        self._add_dimension_row(
            dimension_form,
            "Corner radius r",
            self.radius_spin,
        )
        self._add_dimension_row(
            dimension_form,
            "X-transition radius",
            self.x_radius_spin,
        )
        self._add_dimension_row(dimension_form, "X depth t1", self.t1_spin)
        self._add_dimension_row(dimension_form, "Z depth t2", self.t2_spin)
        self._add_dimension_row(dimension_form, "Z breadth f", self.f_spin)
        self._add_dimension_row(dimension_form, "X breadth g", self.g_spin)
        self._add_dimension_row(
            dimension_form,
            "X-depth angle",
            self.x_angle_spin,
        )
        self._add_dimension_row(
            dimension_form,
            "Z-depth angle",
            self.z_angle_spin,
        )
        root.addWidget(dimension_group)

        diagram_group = QtWidgets.QGroupBox("Profile cue (local X/Z section)")
        diagram_layout = QtWidgets.QVBoxLayout(diagram_group)
        self.profile_diagram = ProfileDiagramWidget()
        diagram_layout.addWidget(self.profile_diagram)
        root.addWidget(diagram_group)

        self.full_circle_check = QtWidgets.QCheckBox("Full circle (revolve complete circumference)")
        self.full_circle_check.setToolTip(
            "When checked the relief is revolved around the full 360 deg circumference. "
            "Uncheck to limit the relief to the selected arc extent only."
        )
        self.full_circle_check.setChecked(True)
        self.full_circle_check.toggled.connect(self._schedule_preview)

        if self.context.is_full_circle:
            self.full_circle_check.setVisible(False)
            self.full_circle_check.setEnabled(False)
        root.addWidget(self.full_circle_check)

        self.reverse_check = QtWidgets.QCheckBox("Reverse axial direction")
        self.reverse_check.setToolTip(
            "Use this only when the automatic shoulder-side detection points "
            "the preview in the wrong direction."
        )
        root.addWidget(self.reverse_check)

        self.status_label = QtWidgets.QLabel("No preview yet.")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "QLabel { padding: 5px; border: 1px solid palette(mid); }"
        )
        root.addWidget(self.status_label)
        root.addStretch(1)

        notice = QtWidgets.QLabel(
            "E/F/G/H data: IS 3428:2009, derived from DIN 509:2006. "
            "This tool does not claim DIN 509:2022 certification."
        )
        notice.setWordWrap(True)
        notice.setStyleSheet("QLabel { color: palette(mid); font-size: 9pt; }")
        root.addWidget(notice)

        self._set_dimensions_enabled(False)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        for spin in self._dimension_spins():
            spin.valueChanged.connect(self._on_dimension_changed)
        self.reverse_check.toggled.connect(self._schedule_preview)

    def _dimension_spin(self, suffix=" mm", maximum=1000.0):
        spin = QtWidgets.QDoubleSpinBox()
        spin.setDecimals(4)
        spin.setRange(0.0, maximum)
        spin.setSingleStep(0.05)
        spin.setSuffix(suffix)
        spin.setKeyboardTracking(False)
        return spin

    def _add_dimension_row(self, form, label_text, widget):
        label = QtWidgets.QLabel(label_text)
        form.addRow(label, widget)
        self.dimension_rows[label_text] = (label, widget)

    def _dimension_spins(self):
        return (
            self.radius_spin,
            self.x_radius_spin,
            self.t1_spin,
            self.t2_spin,
            self.f_spin,
            self.g_spin,
            self.x_angle_spin,
            self.z_angle_spin,
        )

    def _set_dimensions_enabled(self, enabled):
        for spin in self._dimension_spins():
            spin.setEnabled(enabled)
        self.reverse_check.setEnabled(enabled)

    def _set_row_visible(self, name, visible):
        label, widget = self.dimension_rows[name]
        label.setVisible(visible)
        widget.setVisible(visible)

    def _configure_rows(self, profile_type):
        self._set_row_visible("Corner radius r", True)
        self._set_row_visible(
            "X-transition radius",
            profile_type in (PROFILE_E, PROFILE_F, PROFILE_CUSTOM),
        )
        self._set_row_visible("X depth t1", True)
        self._set_row_visible(
            "Z depth t2",
            profile_type in (PROFILE_F, PROFILE_G, PROFILE_H, PROFILE_CUSTOM),
        )
        self._set_row_visible("Z breadth f", True)
        self._set_row_visible(
            "X breadth g",
            profile_type in (PROFILE_F, PROFILE_G, PROFILE_H, PROFILE_CUSTOM),
        )
        self._set_row_visible("X-depth angle", True)
        self._set_row_visible("Z-depth angle", True)

        reference_only = profile_type in (PROFILE_G, PROFILE_H)
        self.f_spin.setEnabled(not reference_only)
        self.g_spin.setEnabled(False)
        self.x_radius_spin.setEnabled(
            profile_type in (PROFILE_E, PROFILE_F, PROFILE_CUSTOM)
        )
        self.x_angle_spin.setEnabled(True)
        self.z_angle_spin.setEnabled(profile_type != PROFILE_E)
        g_tooltip = (
            "Reference breadth calculated from the depths, radii, and angles."
            if profile_type in (PROFILE_F, PROFILE_G, PROFILE_H, PROFILE_CUSTOM)
            else ""
        )
        self.f_spin.setToolTip(
            "Reference breadth calculated from the fixed insert geometry."
            if reference_only
            else ""
        )
        self.g_spin.setToolTip(g_tooltip)

    def _on_preset_changed(self, index):
        preset_id = self.preset_combo.itemData(index)
        if not preset_id:
            self._selected_preset_id = None
            self._profile_type = None
            self.profile_label.setText("-")
            self._set_dimensions_enabled(False)
            self.modified_label.setText("Choose a preset to start the live preview.")
            self.profile_diagram.set_parameters(None)
            self._hide_preview_and_show_source()
            return

        parameters = load_preset(preset_id)
        self._selected_preset_id = preset_id
        self._profile_type = parameters.profile_type
        self._modified = False
        self.profile_label.setText(parameters.profile_type)
        self._set_dimensions_enabled(True)
        self._configure_rows(parameters.profile_type)

        self._updating = True
        try:
            self.radius_spin.setValue(parameters.radius)
            self.x_radius_spin.setValue(
                parameters.x_transition_radius
                if parameters.x_transition_radius > 0.0
                else parameters.radius
            )
            self.t1_spin.setValue(parameters.t1)
            self.t2_spin.setValue(parameters.t2)
            self.f_spin.setValue(parameters.width_f)
            self.g_spin.setValue(parameters.width_g)
            self.x_angle_spin.setValue(parameters.runout_angle_deg)
            self.z_angle_spin.setValue(parameters.shoulder_angle_deg)
        finally:
            self._updating = False
        self.modified_label.setText("Preset values loaded.")
        self._update_reference_fields()
        self.profile_diagram.set_parameters(parameters)
        self._schedule_preview()

    def _on_dimension_changed(self, _value):
        if self._updating or not self._selected_preset_id:
            return
        self._modified = True
        self.modified_label.setText("Modified values - standard preset overridden.")
        self._update_reference_fields()
        try:
            self.profile_diagram.set_parameters(self._parameters_from_ui())
        except ReliefError:
            pass
        self._schedule_preview()

    def _update_reference_fields(self):
        if self._profile_type not in (
            PROFILE_F,
            PROFILE_G,
            PROFILE_H,
            PROFILE_CUSTOM,
        ):
            return
        try:
            parameters = self._parameters_from_ui()
            width_f, width_g = profile_reference_dimensions(parameters)
        except ReliefError:
            return
        self._updating = True
        try:
            if self._profile_type in (PROFILE_G, PROFILE_H):
                self.f_spin.setValue(width_f)
            self.g_spin.setValue(width_g)
        finally:
            self._updating = False

    def _parameters_from_ui(self):
        if not self._profile_type:
            raise ReliefError("Choose a relief preset first.")
        preset_id = "MODIFIED" if self._modified else self._selected_preset_id
        return ReliefParameters(
            profile_type=self._profile_type,
            preset_id=preset_id,
            radius=self.radius_spin.value(),
            t1=self.t1_spin.value(),
            t2=self.t2_spin.value(),
            width_f=self.f_spin.value(),
            width_g=self.g_spin.value(),
            runout_angle_deg=self.x_angle_spin.value(),
            shoulder_angle_deg=self.z_angle_spin.value(),
            x_transition_radius=self.x_radius_spin.value(),
        )

    def _schedule_preview(self, *_args):
        if not self._selected_preset_id:
            return
        try:
            self.profile_diagram.set_parameters(self._parameters_from_ui())
        except ReliefError:
            pass
        self.status_label.setText("Updating preview...")
        self._timer.start()

    def _ensure_preview(self):
        if self.preview is not None and self.document.getObject(self.preview.Name):
            return self.preview
        self.preview = self.document.addObject("Part::Feature", "_GrindingReliefPreview")
        self.preview.Label = "Grinding Relief Preview (temporary)"
        self.preview.ViewObject.ShapeColor = (0.85, 0.10, 0.95)
        self.preview.ViewObject.LineColor = (0.40, 0.05, 0.55)
        self.preview.ViewObject.Transparency = 0
        self.preview.ViewObject.Selectable = False
        try:
            self.preview.ViewObject.BackfaceCulling = False
        except Exception:
            pass
        try:
            self.preview.ViewObject.DisplayOrder = 1000
        except Exception:
            pass
        return self.preview

    def _hide_preview_and_show_source(self):
        if self.preview is not None and self.document.getObject(self.preview.Name):
            self.preview.ViewObject.Visibility = False
        if self.document.getObject(self.context.target.Name):
            self.context.target.ViewObject.Visibility = self.source_visibility

    def _set_error(self, message):
        self.status_label.setText(message)
        self.status_label.setStyleSheet(
            "QLabel { color: #b42318; padding: 5px; "
            "border: 1px solid #b42318; }"
        )
        self._hide_preview_and_show_source()

    def _set_success(self, parameters, warnings, result):
        removed = self.context.source_shape.Volume - result.Volume
        parts = [
            "Preview valid: {} profile, removed volume {:.6g} mm^3.".format(
                parameters.profile_type,
                removed,
            )
        ]
        for wrn in warnings:
            if wrn.severity == "warning":
                parts.append("[!] {}".format(wrn.message))
            else:
                parts.append("[i] {}".format(wrn.message))

        text = "\n".join(parts)
        self.status_label.setText(text)

        has_warning = any(wrn.severity == "warning" for wrn in warnings)
        if has_warning:
            self.status_label.setStyleSheet(
                "QLabel { color: #b06a11; padding: 5px; "
                "border: 1px solid #b06a11; }"
            )
        else:
            self.status_label.setStyleSheet(
                "QLabel { color: #16794b; padding: 5px; "
                "border: 1px solid #16794b; }"
            )

    def _refresh_preview(self):
        if App.ActiveDocument is not self.document:
            self._set_error("The active document changed; cancel and run the macro again.")
            return False
        try:
            parameters = self._parameters_from_ui()
            warnings = check_parameter_warnings(parameters)
            cutter = build_cutter(
                self.context,
                parameters,
                reverse=self.reverse_check.isChecked(),
                make_full_circle=self.full_circle_check.isChecked(),
            )
            result = validate_cut_result(self.context.source_shape, cutter)
            relief_shell = build_relief_shell(
                self.context,
                parameters,
                reverse=self.reverse_check.isChecked(),
                make_full_circle=self.full_circle_check.isChecked(),
            )
            preview = self._ensure_preview()
            preview.Shape = relief_shell
            preview.ViewObject.Visibility = True
            self.context.target.ViewObject.Visibility = False
            self.document.recompute()
            self._last_parameters = parameters
            self._last_cutter = cutter
            self._last_result = result
            self._set_success(parameters, warnings, result)
            return True
        except ReliefError as exc:
            self._last_parameters = None
            self._last_cutter = None
            self._last_result = None
            self._set_error(str(exc))
            return False
        except Exception:
            App.Console.PrintError(traceback.format_exc())
            self._set_error("Unexpected preview error; see the Report view.")
            return False

    def _remove_preview(self):
        if self.preview is not None and self.document.getObject(self.preview.Name):
            self.document.removeObject(self.preview.Name)
            self.document.recompute()
        self.preview = None

    def _restore_selection(self, select_result=None):
        Gui.Selection.clearSelection()
        if select_result is not None:
            Gui.Selection.addSelection(select_result)
            return
        if self.document.getObject(self.context.target.Name):
            try:
                Gui.Selection.addSelection(self.context.target, self.context.subname)
            except Exception:
                Gui.Selection.addSelection(self.context.target)

    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.StandardButton
        return buttons.Ok | buttons.Cancel

    def accept(self):
        global _ACTIVE_PANEL
        self._timer.stop()
        if not self._refresh_preview():
            return False
        parameters = self._last_parameters

        try:
            self._remove_preview()
            self.context.target.ViewObject.Visibility = self.source_visibility
            feature = apply_editable_relief(
                self.document,
                self.context,
                parameters,
                reverse=self.reverse_check.isChecked(),
                make_full_circle=self.full_circle_check.isChecked(),
            )
            self.document.commitTransaction()
            self.document.recompute()
            _ACTIVE_PANEL = None
            return True
        except ReliefError as exc:
            self._set_error(str(exc))
        except Exception:
            App.Console.PrintError(traceback.format_exc())
            self._set_error("Unexpected creation error; see the Report view.")

        self._ensure_preview()
        self._refresh_preview()
        return False

    def reject(self):
        global _ACTIVE_PANEL
        self._timer.stop()
        try:
            if self.document.HasPendingTransaction:
                self.document.abortTransaction()
            self.document.recompute()
        finally:
            if self.document.getObject(self.context.target.Name):
                self.context.target.ViewObject.Visibility = self.source_visibility
            _ACTIVE_PANEL = None
        return True


def run():
    """Validate selection, open one transaction, and show the task panel."""
    global _ACTIVE_PANEL

    version = App.Version()
    if int(version[0]) < 1 or (int(version[0]) == 1 and int(version[1]) < 1):
        _message(
            "Grinding Relief",
            "Grinding Relief requires FreeCAD 1.1 or newer.",
            critical=True,
        )
        return None
    if App.ActiveDocument is None:
        _message("Grinding Relief", "Open a document and select one shoulder edge.")
        return None
    if _ACTIVE_PANEL is not None:
        _message("Grinding Relief", "Grinding Relief is already active.")
        return _ACTIVE_PANEL
    try:
        if Gui.Control.activeDialog():
            _message(
                "Grinding Relief",
                "Close the current Tasks-panel operation before starting Grinding Relief.",
            )
            return None
    except AttributeError:
        pass

    try:
        context = analyze_selection()
    except ReliefError as exc:
        _message("Grinding Relief - invalid selection", str(exc))
        return None

    document = App.ActiveDocument
    document.openTransaction("Create Grinding Relief")
    try:
        panel = ReliefTaskPanel(context)
        _ACTIVE_PANEL = panel
        Gui.Control.showDialog(panel)
        return panel
    except Exception:
        if document.HasPendingTransaction:
            document.abortTransaction()
        _ACTIVE_PANEL = None
        App.Console.PrintError(traceback.format_exc())
        _message(
            "Grinding Relief",
            "Could not open the task panel; see the Report view.",
            critical=True,
        )
        return None
