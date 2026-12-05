# Bundle manifest and evidence contract

For the optional Energy Technology 17-question assessment, see
[energy-technology.md](energy-technology.md). Add `--journal-profile energy-technology`
and explicit `journal_context` when available; internal verdicts remain distinct
from journal recommendations and personal reviewer declarations.

## Minimal submission manifest

Paths resolve relative to the manifest, not the shell working directory. Absolute paths are also accepted. IDs must be unique simple letters, digits, underscores or hyphens. Different directories may contain the same basename safely.

```json
{
  "schema_version": 1,
  "bundle_id": "paper-revision-R26",
  "render_dpi": 150,
  "documents": [
    {"id": "MS", "role": "manuscript", "path": "manuscript.docx", "version": "R26", "view": "accepted"},
    {"id": "SI", "role": "si", "path": "supplement.docx", "version": "R26"},
    {"id": "TABLES", "role": "tables", "path": "tables.docx", "version": "R26"},
    {"id": "F5", "role": "figures", "path": "Figure5.png", "version": "R26"},
    {"id": "RT", "role": "response", "path": "response.docx", "version": "R26"},
    {"id": "COMMENTS", "role": "reviewer_comments", "path": "decision-letter.pdf"}
  ],
  "checks": []
}
```

This is a schema example, not an assertion that those files are present. Enumerate all requested components. Embedded figures are automatically extracted from active DOCX relationships; separate exported originals can additionally be included. Use `supporting` for data dictionaries or source excerpts. Output covers only listed inputs; an omitted file cannot have been reviewed. Current sources remain unchanged.

## Formats and extraction

| Input | Evidence prepared | Limit |
|---|---|---|
| DOCX | Accepted/original text, stable paragraph/table-cell locators, headers/footnotes, active images, derivative Office file, PDF, every page PNG | Unsupported revision constructs are explicit gaps; derived pagination is uncertified |
| PDF | Page text and every page PNG | Image-only PDFs have a text-extraction gap; still attach pages for visual review |
| PPTX | Slide text, cells, notes, images and rendered slides | Grouped shapes may require additional inspection |
| PNG/JPEG/TIFF/BMP/GIF/WebP | Raster frames and hashes | Resource limits produce explicit omissions |
| CSV/TSV | Cell locators preserving quoted multiline cells | No claim about a final table's typeset layout |
| TXT/MD/TEX/QMD/JSON/YAML | UTF-8 text with line locators | Supply a final PDF for rendered layout; embedded code is never executed |
| SVG | Coverage gap | Provide a PNG/PDF export; no untrusted SVG execution |

Default rasterization is 120 DPI, configurable from 72 to 300. Current limits are 100 MiB/source, 250 MiB expanded Office archive, 200 documents, 200 rendered pages/document and 80 million pixels/image. Frame/page limits, unsupported content, missing dependencies and failed conversions are recorded, never silently treated as reviewed.

`bundle.json` contains source names/hashes, view/version, extracted blocks, relative artifact paths, render provenance, image hashes, caption links, and gaps. `preflight.json` contains deterministic checks. `visual-reviews.json` contains the individual live model image reports. `model-review.json` is the synthesis output before enforced coverage/verdict safeguards. Final JSON records both model and effective verdicts plus all invocation evidence.

DOCX content controls wrapping table rows, cells, or cell paragraphs retain their document order and cell evidence. Malformed DOCX/PPTX XML is a preparation failure with exit 2 and a failed status, not a successful extraction or a model verdict.

## Optional deterministic checks

Declare only evidence relationships whose sample/condition identity you have verified. Select exactly one source block and one value. A missing or ambiguous selection yields `UNVERIFIED` and a coverage gap. Source precision and analytical basis remain part of the comparison.

```json
{
  "id": "hc-longan-500-combustion",
  "type": "numeric_consistency",
  "severity": "medium",
  "description": "Response combustion H/Corg versus Table 3",
  "allow_rounding": true,
  "absolute_tolerance": "0",
  "observations": [
    {
      "document": "RT",
      "locator": "P076",
      "pattern": "([0-9]+\\.[0-9]+) combustion",
      "unit": "mol/mol",
      "basis": "combustion Corg"
    },
    {
      "document": "TABLES",
      "locator": "T003:R012:C004",
      "unit": "mol/mol",
      "basis": "combustion Corg"
    }
  ]
}
```

Locators above refer to one R26 source version; verify extraction before reuse. `contains` can replace the exact locator but must match one block. A regex named group `value` is preferred; otherwise the first captured group or complete match is used. `occurrence` is one-based and must be explicit when multiple values are intentionally selected.

Numeric comparison permits rounding to the coarser displayed decimal precision: 0.617 versus 0.62 passes; 0.617 versus 0.65 fails. Two values displayed to the same precision remain distinct: 33.81 versus 33.80 fails. Unit/basis differences are `UNVERIFIED`, even for numerically equal values; perform and document conversions explicitly rather than guessing.

Other check types:

- `sum`: `terms` observation list, `expected` decimal string and `absolute_tolerance`. For three two-decimal proximate components, an explicitly justified aggregate rounding tolerance is 0.015 percentage point.
- `product`: `factors` observation list and `total` observation. Keep per-condition replication distinct from total samples.
- `table_equality`: `tables: [{"document":"MS","table":1},{"document":"TABLES","table":1}]`. Compare normalized cell text and row/column coordinates, including headers.

For PPTX, `table` is a one-based ordinal across the presentation in slide/shape order. Evidence still uses the exact slide/shape/cell locator, such as `SLIDE002:SHAPE001:R002:C002`. This permits comparisons against DOCX or CSV/TSV tables without dropping the slide location.

These checks verify declared relationships. They do not automatically infer every scientific relationship or establish external literature truth. Findings retain both source locations. Model review supplies broader cross-file reasoning and graph interpretation.

## CLI behavior

`--prepare-only` creates no independent-review verdict. `--no-render` explicitly leaves Office/PDF visual coverage incomplete. `--image-batch-size` accepts 1–16 (default 6), and every prepared asset must be accounted for; no sampling. `--timeout` is per invocation (default 900 seconds, or `CODEX_TIMEOUT`), including each image batch and synthesis. Total elapsed time can exceed a single invocation timeout.

`CODEX_REVIEW_PYTHON` selects the Python interpreter used by the legacy shell wrapper. `--codex-bin` selects an installed CLI executable and is also used by clearly labeled transport-test stubs. Do not report stub runs as live model reviews. Reports contain source text and should be handled with the same access restrictions as their inputs.

A repeated invocation in a directory containing that round's completed JSON or Markdown report exits 2 before loading new inputs. It preserves the completed status, reports, logs and prepared evidence, including when the new manifest is invalid or `--prepare-only` is requested.
