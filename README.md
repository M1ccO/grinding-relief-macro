# Grinding Relief Macro

Grinding Relief creates one editable parametric feature for a complete circular
edge at an external shaft shoulder. Version 0.3 targets FreeCAD 1.1.x.

## Install

Copy both of these items into the FreeCAD macro directory:

- `GrindingRelief.FCMacro`
- the complete `grinding_relief` folder

On this machine the configured macro directory is:

`C:\Users\Omistaja\AppData\Roaming\FreeCAD\Macro`

Run the macro from **Macro > Macros**, or assign `GrindingRelief.FCMacro` to a
custom toolbar button.

## Use

1. Select exactly one complete circular edge where a smaller external cylinder
   meets a perpendicular, outward-extending shoulder face.
2. Run **Grinding Relief**.
3. Choose a preset manually. Adjust X/Z depths, widths, radii, and angles while
   inspecting the live profile diagram and opaque 3D preview:
   - `t1` and **X-depth angle** control the radial/X-depth shaft runout.
   - `t2` and **Z-depth angle** control the axial/Z-depth shoulder side.
   - **Corner radius r** controls only the main corner relief.
   - **X-transition radius** independently blends the X-depth floor into the
     shaft runout. Presets initially give both radii the standard value, but
     editing one no longer changes the other.
4. Use **Reverse axial direction** only if the preview points the wrong way.
5. Press **OK** to create one `GrindingRelief` feature, or **Cancel** to leave
   the document unchanged.

For a PartDesign source, `GrindingRelief` is created inside the same Body and
becomes its Tip. It references the previous feature and exposes all relief
values in the Data property editor. Changing `DepthX`, `DepthZ`, `WidthX`,
`WidthZ`, `Radius`, `XTransitionRadius`, `XDepthAngle`, or `ZDepthAngle`
recomputes the feature.
Deleting the feature returns the Body history to the preceding operation.

For a non-PartDesign source, the same parameters are stored in a
`Part::FeaturePython` result. The cut is calculated internally, but no external
`Part::Cut` or hidden cutter object is left in the model tree.

G/H `f` and `g` values are reference breadths calculated from the primary
`r`, `t1`, `t2`, and fixed-angle insert geometry. They are displayed read-only.

## Standards note

The E/F/G/H dimensions and profile angles are implemented from IS 3428:2009,
whose foreword states that it was derived from DIN 509:2006. The macro does not
claim compliance or certification with DIN 509:2022. Always confirm the selected
relief against the drawing, manufacturing process, and current applicable
standard.

## MVP limitations

- External shaft shoulders only; internal bores are rejected.
- One full circular edge, one cylindrical face, and one planar shoulder face.
- FreeCAD 1.1.x and millimetre-based standard data.
- Scaled `App::Link` objects and ambiguous imported topology are rejected.
- Spreadsheet, PartDesign Groove, FeaturePython reattachment, and workbench
  packaging are deferred.

## Tests

Run the headless suite from PowerShell:

```powershell
.\run_tests.ps1
```

The suite exercises every preset, independent X/Z angles, custom geometry,
translated and rotated shafts, reversed shoulders, PartDesign Bodies, invalid
selections, STEP round-trips, editable recompute, and save/reopen persistence.

With FreeCAD closed, run the real Tasks-panel lifecycle smoke test:

```powershell
.\run_gui_smoke.ps1
```

It checks the vector profile cue, live preview, direction reversal, Cancel
cleanup, editable in-Body creation, property recompute, and single-step Undo in
an isolated hidden FreeCAD GUI process.
