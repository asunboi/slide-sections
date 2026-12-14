# Slide Sections

A local PowerPoint footer builder. Select slides, name each section, and export a new `.pptx` with one circle per slide, a filled circle for the current slide, and pale labels for the other sections.

[Download the Mac app](https://github.com/asunboi/slide-sections/releases/latest) · [Browse releases](https://github.com/asunboi/slide-sections/releases)

Supports independent projects within one presentation, compact section spacing, template-aware footer placement, and automatic logo / slide-number defaults. All presentation processing happens locally.

## Start

Download and unzip the Mac release, then double-click **Slide Sections.app**. It opens in its own window, starts the local engine automatically, and uses native Open and Save dialogs. No browser or Terminal window is needed. You can move the app to Applications and drag its icon to the Dock for a permanent launch button. Quit with Command-Q; its local engine stops with it.

**Launch.command** also opens the native app when it is beside this folder. If you have only the source folder, the launcher starts the browser version; keep its Terminal window open while using that version.

Alternatively, from this folder:

```sh
python3 app.py
```

The browser opens at `http://127.0.0.1:8765`. If that port is busy, the app chooses a nearby port and prints its address. Python 3.9 or newer is sufficient; there are no required Python packages, npm packages, cloud services, or API keys.

The prebuilt native app supports Apple Silicon and macOS 13 or newer. Python 3.9+ must be installed separately. Local LibreOffice and Poppler are optional for thumbnails. The app bundle includes its interface and footer engine, so moving it does not depend on the source folder. The release is ad hoc signed, not Developer ID notarized; you can also build the app from source using the instructions below.

Native keyboard shortcuts: Command-O opens a PowerPoint, Command-S exports, and Command-Q quits. The on-screen **Open PowerPoint** and **Export .pptx** buttons do the same jobs.

## Use

1. Open a `.pptx` file, drag it onto the page, or try the sample deck.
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

Open **Footer appearance** to change the font, label and dot sizes, spacing, colors, side margin, footer height, and bottom inset. Sections are packed from the left: each starts immediately after the previous section's label or dots, plus **Section spacing** (18 pt by default). They are not stretched to fill the slide width. Arial and the dark/pale style in the reference are the defaults. Oversized layouts show a fit message for the affected project and block export until adjusted.

The default matches the supplied Scripps example: a footer about **41.86 pt high**, **0 pt bottom inset**, transparent background, the original logo at bottom left, and an Arial 12 pt slide number at bottom right. When a deck has an existing footer line, the app measures its position and uses that footer height. Navigation starts after the logo with a 12 pt gap and stops before the number area. A solid background, if enabled, covers only that navigation area.

**Template footer** has **Add logo when missing** and **Add slide numbers when missing**, both enabled by default. These apply to every slide, including slides without sections. Existing slide/layout/master logo images and slide-number placeholders are preserved. The app skips an existing footer line instead of drawing a second one. Missing branding uses the actual logo extracted from the supplied example and a native automatic slide-number field; numbering remains continuous across project resets and respects the deck’s starting slide number. Unchecking either setting stops adding that element; it does not delete original template content.

Use **Footer appearance → Use template defaults** to restore this setup. Old saved setups using the former stock 48 pt height / 8 pt inset are upgraded automatically; customized geometry is retained. Manually drawn navigation footers, logos flattened into a background, and elements nested inside arbitrary groups are not automatically identified. Preview those decks before exporting.

Labels and circles are ordinary editable PowerPoint shapes, grouped together under the object name `SlideSections.footer.v1`. You can move the group or ungroup it in PowerPoint. Reopening an exported deck in this app restores its setup. Subsequent exports replace the app's footer instead of duplicating it. Slide IDs are used to remap saved assignments when slides are reordered or deleted in PowerPoint; newly inserted slides remain unassigned. Duplicating a slide creates a new ID, so assign that copy explicitly. If all generated footer groups are deleted or ungrouped manually, use a saved setup file to restore the configuration.

**Save section setup** downloads a reusable JSON file. **Load section setup** applies one to the open deck and checks its slide count. Setup JSON uses slide numbers, so use it with the same slide order. Section settings are also saved in this browser for the same input file; the presentation itself is not stored in browser storage.

## Thumbnails

The app uses local LibreOffice and Poppler when available to render slide thumbnails. It detects the bundled Codex tools on this computer, binaries on `PATH`, and a standard macOS LibreOffice installation. Rendering runs locally on a temporary copy. Export does not pass through LibreOffice.

If the renderer is absent or cannot render a deck, slide numbers, titles, and text outlines remain available. Footer creation and export still work. Rendered previews can differ from PowerPoint for unusual fonts, animations, and effects; check the exported deck in PowerPoint before presenting. The standalone footer preview uses estimated font metrics, so unusually wide custom fonts may need additional spacing.

## Command-line use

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
  "style": {"font": "Arial", "fontSize": 14, "dotSize": 5}
}
```

Omitted style fields use the defaults. Omit `resetAt` or use an empty list for one continuous footer. In the example, slide 7 starts a new independent footer. The CLI is suitable for rerunning a saved setup after content edits that keep the slide order intact.

## Scope and implementation

- Standard, unencrypted `.pptx` files; up to 1,000 slides and 150 MB compressed / 800 MB expanded. Legacy `.ppt`, macro-enabled `.pptm`, and Strict Open XML are not supported.
- The app listens only on the loopback address and loads no external scripts, fonts, or services. Uploaded files and render copies stay on this computer. Temporary copies are removed on a normal shutdown.
- The source ZIP package is copied, and only slide XML receiving or losing a managed footer is rewritten. Slide masters, layouts, notes, existing media, and charts are copied with their original bytes. Adding a missing logo adds one shared image, an image relationship for each affected slide, and a PNG content type when needed; existing relationships are retained. Existing slide objects remain in place. Digitally signed files should be re-signed after any edit.
- Shape groups use [PowerPoint's native Open XML group shape format](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.presentation.groupshape).
- Validation covers package preservation, five-dot/current-dot behavior, noncontiguous selections, 4:3 dimensions, XML escaping, overflow, repeated export, and restoration after slide reordering.

Run the regression checks with:

```sh
python3 -m unittest -v test_deck.py test_template.py
node test_sections.cjs
```

Files: `app.py` is the local server and CLI; `deck.py` is the PPTX engine; `static/` contains the interface; `test_deck.py` contains the regression checks.

## Rebuild the Mac app

`mac/SlideSections.swift` is the AppKit/WebKit wrapper. `mac/Icon.swift` draws its icon. With Apple's command-line developer tools installed:

```sh
python3 mac/build_app.py --output '/path/to/new/Slide Sections.app'
```

Choose a new output path. The builder compiles for the current Mac, bundles the Python engine and interface, and applies an ad hoc signature for local use. Add `--universal` to compile both Apple Silicon and Intel binaries. Distribution outside this Mac is not Developer ID notarized.
