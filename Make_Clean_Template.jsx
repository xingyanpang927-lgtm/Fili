#target indesign

// ============================================================
//  Make_Clean_Template.jsx
//  Strips all placed images from Img_## frames on every page,
//  leaving the layout, grid, typography, and frame naming intact.
//  Saves the result as Template_Clean.indd beside the original.
//  Run this once on your personal Template.indd to produce the
//  ship-ready version.
// ============================================================

function main() {
    if (app.documents.length === 0) {
        alert("Open your Template.indd in InDesign first, then run this script.");
        return;
    }

    var doc = app.activeDocument;

    if (!confirm(
        "This will remove all placed images from every Img_## frame in:\n\n" +
        doc.name + "\n\n" +
        "The result is saved as Template_Clean.indd beside the original.\n" +
        "Your original file is NOT modified.\n\n" +
        "Continue?")) { return; }

    // ── 1. Save a copy to work on ─────────────────────────────────────
    var origFile = doc.fullName;
    var cleanFile = new File(origFile.parent.fsName + "/Template_Clean.indd");
    doc.saveACopy(cleanFile);
    $.writeln("Saved working copy: " + cleanFile.fsName);

    // Open the copy (we modify the copy, not the original)
    var cleanDoc = app.open(cleanFile);

    // ── 2. Strip all placed images from Img_## frames ─────────────────
    var removed = 0, cleared = 0;

    for (var p = 0; p < cleanDoc.pages.length; p++) {
        var items = cleanDoc.pages[p].allPageItems;
        for (var i = 0; i < items.length; i++) {
            var it = items[i];
            var nm = "";
            try { nm = String(it.name); } catch(e) { continue; }
            if (nm.indexOf("Img_") !== 0) continue;

            // Remove any placed graphic inside this frame
            try {
                if (it.images && it.images.length > 0) {
                    it.images[0].remove();
                    removed++;
                }
            } catch(e) {}

            // Reset fill to None (removes the black placeholder fill)
            try { it.fillColor = "None"; } catch(e) {}

            // Add a visible placeholder stroke so the frame is easy to see
            try {
                it.strokeColor   = cleanDoc.colors.itemByName("Black");
                it.strokeWeight  = 0.5;
            } catch(e) {}

            cleared++;
        }
    }

    // ── 3. Clear text frames to generic placeholders ──────────────────
    var TEXT_PLACEHOLDERS = {
        "PageTitle":   "Category Title",
        "PageTitle#3": "Material / Subfolder Name",
        "PageTitle#4": "",
        "ProjectName": "Project Name",
        "Citation":    "Fig.1 Category · Date",
        "Text_01":     "Body text column 1",
        "Text_02":     "Body text column 2",
        "Text_03":     "Body text column 3",
    };

    for (var p = 0; p < cleanDoc.pages.length; p++) {
        var tfs = cleanDoc.pages[p].textFrames;
        for (var t = 0; t < tfs.length; t++) {
            var tf = tfs[t], tnm = "";
            try { tnm = String(tf.name); } catch(e) { continue; }
            if (TEXT_PLACEHOLDERS.hasOwnProperty(tnm)) {
                try { tf.contents = TEXT_PLACEHOLDERS[tnm]; } catch(e) {}
            }
        }
    }

    // ── 4. Remove all document links (disconnects from local paths) ────
    var links = cleanDoc.links;
    for (var l = links.length - 1; l >= 0; l--) {
        try { links[l].unlink(); } catch(e) {}
    }

    // ── 5. Save and close ─────────────────────────────────────────────
    cleanDoc.save(cleanFile);
    $.writeln("Saved clean template: " + cleanFile.fsName);

    var finalSize = Math.round(cleanFile.length / (1024 * 1024));

    alert(
        "✅ Template_Clean.indd saved!\n\n" +
        "Pages: " + cleanDoc.pages.length + "\n" +
        "Img_ frames cleared: " + cleared + "\n" +
        "Images removed: " + removed + "\n" +
        "File size: ~" + finalSize + " MB\n\n" +
        "Location:\n" + cleanFile.fsName + "\n\n" +
        "Review the clean template, then copy it into your Fili variant\n" +
        "folders (01_Template/) and commit it to GitHub."
    );
}

main();
