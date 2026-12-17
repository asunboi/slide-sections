# Slide Sections

Slide Sections 2 is a local scientific slide editor for macOS. Open a PowerPoint presentation, step through its animation builds, adjust figures and text, and export an editable copy. The section footer builder is available in the same window.

[Download the Mac app](https://github.com/asunboi/slide-sections/releases/latest) · [Browse releases](https://github.com/asunboi/slide-sections/releases)

This checkout contains the editor. Older GitHub releases may contain only the footer builder. All presentation processing happens locally.

## Start

Download and unzip the Mac release, then double-click **Slide Sections.app**. It opens in its own window, starts the local engine automatically, and uses native Open and Save dialogs. No browser or Terminal window is needed. You can move the app to Applications and drag its icon to the Dock for a permanent launch button. Quit with Command-Q; its local engine stops with it.

**Launch.command** also opens the native app when it is beside this folder. If you have only the source folder, the launcher starts the browser version; keep its Terminal window open while using that version.

Alternatively, from this folder:

```sh
python3 app.py
```

The browser opens at `http://127.0.0.1:8765`. If that port is busy, the app chooses a nearby port and prints its address. Python 3.9 or newer is sufficient; there are no required Python packages, npm packages, cloud services, or API keys.

The prebuilt native app supports Apple Silicon and macOS 13 or newer. Python 3.9+ must be installed separately. Local LibreOffice and Poppler enable thumbnails and rendered previews. The app bundle includes the interface and editing engine, so moving it does not depend on the source folder. The release is ad hoc signed, not Developer ID notarized; you can also build the app from source using the instructions below.

The toolbar stays at the top as you scroll. Click **Export .pptx** to save a new copy. In the Mac app you can also press **Command-S** or choose **File → Export PowerPoint…**. Command-O opens a presentation and Command-Q quits.

## Edit slides

Choose **Try the sample deck** to open slide 3 with two native charts and two animation clicks. The data is illustrative.

1. Switch between **Start**, **Click 1**, and **Click 2**. Select **All layers** to see the complete slide at once. The views share the original PowerPoint objects. Changing the title once changes every view. Each slide still counts once for navigation and slide numbers.
2. Select on the canvas or in **Layers** in the inspector. Shift-click to add or remove a selection. Drag to move, use the green corner to resize, or enter exact dimensions in points. Arrow keys nudge by one point, Shift by ten. Escape clears selection. With nothing selected, left and right step through builds and up and down change slides.
3. Select both charts and choose **Match frames** to copy the first chart’s top and dimensions, then **Match Y range** to use a common numeric range. **Side by side** places objects in selection order. Save the selection under **My layouts**. Select the same number of objects in another slide and apply the layout. Layouts store relative frame positions, sizes, and optional text and chart styles in local web storage. A single-object layout keeps its destination position by default.
4. Try **Edit data** on a chart. Change a value, then check **Preview**. New line and column charts accept tab-separated Excel rows or simple unquoted comma-separated data. Include a header row, category labels, and one or more numeric columns. Each new chart includes a native embedded Excel sheet.
5. Choose **Text** on Click 1 to insert an editable annotation. Set **Hide on** to Click 2 for a one-click note. Existing entrance and exit effects are kept on their original targets. Static objects can be assigned an entrance or exit, including a new click at the end. Slide copies are never needed.
6. Add a PNG or JPEG, replace an existing picture in place, crop its edges in percent, or add an editable credit. Hold Option while dragging an image corner to change its aspect ratio. **Source notes** can store plotting code or a file reference with the project. Code is never executed. To refresh a plot, regenerate it in the original tool and choose **Replace image**.
7. Click **Save project** to download the edit instructions and footer settings. To resume, open the same original PowerPoint, then choose **Load project**. The project checks the file fingerprint before applying edits. It can include image data, source notes, and other private edits. Store it alongside your original. Changes are also cached in local browser storage when space allows. Keep a saved project for important work.
8. Choose **Export .pptx** for a new deck. Reopen that deck in PowerPoint or treat it as a new input. Changes in two separately edited copies are not automatically merged. To preserve existing footers exactly, turn off **Apply section footers on export** under **Section footers**.

### Editing coverage

The canvas is a fast layout approximation. It reads common native text boxes, shapes, groups, raster pictures, and charts. The slide list uses the original thumbnails. **Preview** renders the edited click view locally with LibreOffice when available. Masters, complex formatting, connectors, rotated groups, chart styling and unrecognized diagram or image types may look different on the canvas. Check the export in PowerPoint before presenting.

The editor projects the main click sequence to whole-object visibility. Motion, emphasis, media, interactive triggers, paragraph and sub-object effects retain PowerPoint timing but are not simulated precisely. Replacing text can affect rich run boundaries and text-range animations. Imported animation timing remains under PowerPoint control. Select static objects or create annotations for new reveal and hide effects.

Standard single-plot line, column/bar, area and scatter charts have style controls. Some charts support numeric edits to existing Y series with direct columns of numeric constants in embedded XLSX workbooks or literal values. External links, formulas, special ranges and missing data can require editing in Excel. Pasted images have no underlying chart data. Replacing an image can leave its old bytes in the PowerPoint package. Hiding an object also keeps its content. Neither action redacts a file.

## Section footers

1. Open a `.pptx` and choose **Section footers**.
2. Click slides to select them. Shift-click selects a range. You can also type `1–5, 8, 10–12` into **Select a range**.
3. Enter a section name, such as **Motivation**, and choose **Create section**. Five selected slides produce five dots.
4. Repeat for the other sections. **Edit slides / name** lets you revise a section. Selecting slides already assigned elsewhere moves them into the section you save. **Undo last change** reverses section or appearance changes.
5. Inspect the footer, change the preview slide, and use **Preview on slide** to check its placement.
6. Choose **Export .pptx**. The download is named `your-deck-sections.pptx`; the original file is never overwritten.

Unassigned slides receive no section labels or dots. The logo and slide number are retained or added on every slide by default. Hidden slides are labeled and count as ordinary slides if assigned. Sections appear in the order of their first slide; dots follow slide order within each section. Noncontiguous selections are supported.

## Independent projects and footer resets

For a deck containing two projects, open **Independent projects**, enter the first slide of the second project (for example, `14`), and choose **Add reset**. You can also choose **Reset footer here** on an existing section, or **Use PowerPoint section breaks** to add resets at the deck's existing section boundaries.

Slides before 14 show only the first project's sections. Slides from 14 onward show only the second project's sections, until another reset. Both projects can have their own **Motivation**, **Results**, and **Summary**. Project headings in the sidebar are for organizing the setup; they are not added to the slide footer.

A reset belongs to its slide boundary, so subdividing or renaming an imported section does not move it. If a section or selection crosses a reset, it becomes independently editable sections on each side. Remove a reset to put the sections back into one shared footer, or use **Undo last change** to restore the previous setup. Reset positions are saved in setup JSON and exported PowerPoints. When reopening a deck after deleting a reset's starting slide, the reset moves to the next surviving slide from that project.

## Appearance and editing

Open **Footer appearance** to change the font, sizes, spacing, colors, side margin, footer height, and bottom inset. **Label-to-dot gap** sets the vertical distance from the bottom of the section name's text box to the top of the dots. The default is 6 pt. Try 2 pt for a tighter layout or 0 pt to remove the extra space. The current section appears beside the controls so you can see the change as you type. If the dots would extend outside the footer, a message shows how much height they need.

**Dot spacing** sets the horizontal gap between dots. **Section spacing** sets the space between neighboring sections, 18 pt by default. The sections start at the left and follow each other in slide order.

The default matches the supplied Scripps example: a footer about **41.86 pt high**, **0 pt bottom inset**, transparent background, the original logo at bottom left, and an Arial 12 pt slide number at bottom right. When a deck has an existing footer line, the app measures its position and uses that footer height. Navigation starts after the logo with a 12 pt gap and stops before the number area. A solid background, if enabled, covers only that navigation area.

**Template footer** has **Add logo when missing** and **Add slide numbers when missing**, both enabled by default. These apply to every slide, including slides without sections. Existing slide/layout/master logo images and slide-number placeholders are preserved. The app skips an existing footer line instead of drawing a second one. Missing branding uses the actual logo extracted from the supplied example and a native automatic slide-number field; numbering remains continuous across project resets and respects the deck’s starting slide number. Unchecking either setting stops adding that element; it does not delete original template content.

Use **Footer appearance → Use template defaults** to restore this setup. Old saved setups using the former stock 48 pt height / 8 pt inset are upgraded automatically; customized geometry is retained. Manually drawn navigation footers, logos flattened into a background, and elements nested inside arbitrary groups are not automatically identified. Preview those decks before exporting.

**Lock footer on export** is on by default. On each slide, the app places all the shapes it creates in one native PowerPoint group named `SlideSections.footer.v1`. This includes labels, dots, and any new rule, background, logo, or slide number. The group lock prevents accidental selection, movement, resizing, rotation, and ungrouping in editors that support PowerPoint locks. Existing slide and master elements remain in their original locations, outside the group. To edit the shapes directly, turn off **Lock footer on export** and export another copy. The shapes stay grouped.

Reopening an exported deck in this app restores its setup, including the gap and lock settings. Subsequent exports replace the app's footer instead of duplicating it. Slide IDs are used to remap saved assignments when slides are reordered or deleted in PowerPoint. Newly inserted slides remain unassigned. Duplicating a slide creates a new ID, so assign that copy explicitly. If all generated footer groups are deleted or ungrouped manually, use a saved setup file to restore the configuration.

**Save section setup** downloads a reusable JSON file. **Load section setup** applies one to the open deck and checks its slide count. Setup JSON uses slide numbers, so use it with the same slide order. Section settings are also saved in this browser for the same input file; the presentation itself is not stored in browser storage.

## Thumbnails

The app uses local LibreOffice and Poppler when available to render slide thumbnails. It detects the bundled Codex tools on this computer, binaries on `PATH`, and a standard macOS LibreOffice installation. Rendering runs locally on a temporary copy. Export does not pass through LibreOffice.

If the renderer is absent or cannot render a deck, slide numbers, titles, and text outlines remain available. Footer creation and export still work. Rendered previews can differ from PowerPoint for unusual fonts, animations, and effects; check the exported deck in PowerPoint before presenting. The standalone footer preview uses estimated font metrics, so unusually wide custom fonts may need additional spacing.

## Command-line use

Agents and scripts can use the same editing engine as the interface. These commands inspect a slide and apply a full project, respectively.

```sh
python3 app.py --input talk.pptx --inspect 3
python3 app.py --input talk.pptx --project talk-project.json --output talk-edited.pptx
```

The inspection returns the SHA-256 fingerprint, dimensions in points, PowerPoint shape IDs, object properties, and click events. Use the **actual IDs and fingerprint from this file**. In the example below, slide 3 contains title object 2 and native chart 12. The project edits those two objects and leaves the existing footer alone.

```json
{
  "footers": false,
  "workspace": {
    "version": 1,
    "fingerprint": "replace with the fingerprint from --inspect",
    "slides": {
      "3": {
        "2": {"text": "The groups peak at different times", "bold": true},
        "12": {"y": 188, "h": 230, "chart": {"min": 0, "max": 100, "colors": {"0": "#286452"}}}
      }
    }
  }
}
```

Use **Save project** to see other operations. New objects use an unused ID starting at `nextId`, an `add` type such as `text`, geometry `x, y, w, h` and optional `start` / `end` click numbers. Top-level coordinates are in slide points. Group children use local coordinates. An agent can also modify the JSON, then you can load it for review. There is no embedded AI service.

### Footer-only projects

Save a section setup in the interface, then run:

```sh
python3 app.py --input talk.pptx --project talk-sections.json --output talk-with-footer.pptx
```

The output must be a new path. Example setup:

```json
{
  "resetAt": [7],
  "sections": [
    {"name": "Motivation", "slides": [2, 3, 4, 5, 6]},
    {"name": "Results", "slides": [7, 8, 9]},
    {"name": "Summary", "slides": [10]}
  ],
  "style": {"font": "Arial", "fontSize": 14, "dotSize": 5, "labelDotGap": 6, "lockFooter": true}
}
```

Omitted style fields use the defaults. Omit `resetAt` or use an empty list for one continuous footer. In the example, slide 7 starts a new independent footer. The CLI is suitable for rerunning a saved setup after content edits that keep the slide order intact.

## Scope and implementation

- Standard, unencrypted `.pptx` files; up to 1,000 slides and 150 MB compressed / 800 MB expanded. Legacy `.ppt`, macro-enabled `.pptm`, and Strict Open XML are not supported.
- The app listens only on the loopback address and loads no external scripts, fonts, or services. Uploaded files and render copies stay on this computer. Temporary copies are removed on a normal shutdown.
- The editor patches the necessary XML parts and copies untouched package contents. Slide masters, layouts and notes are preserved. Chart data edits can update an embedded workbook. Adding images or charts adds package parts and relationships. Digitally signed files should be re-signed after edits.
- Shape groups use [PowerPoint's native Open XML group shape format](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.presentation.groupshape).
- Validation covers package preservation, five-dot/current-dot behavior, noncontiguous selections, 4:3 dimensions, XML escaping, overflow, repeated export, and restoration after slide reordering.

Run the regression checks with:

```sh
python3 -m unittest -v test_deck.py test_template.py test_studio.py
node test_sections.cjs
```

The local server and CLI live in `app.py`. See `studio.py` for object changes, `builds.py` for animation views, `plots.py` for chart data, `deck.py` for footer logic, and `static/` for the interface.

## Rebuild the Mac app

`mac/SlideSections.swift` is the AppKit/WebKit wrapper. `mac/Icon.swift` draws its icon. With Apple's command-line developer tools installed:

```sh
python3 mac/build_app.py --output '/path/to/new/Slide Sections.app'
```

Choose a new output path. The builder compiles for the current Mac, bundles the Python engine and interface, and applies an ad hoc signature for local use. Add `--universal` to compile both Apple Silicon and Intel binaries. Distribution outside this Mac is not Developer ID notarized.
