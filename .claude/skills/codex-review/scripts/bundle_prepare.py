"""Prepare review evidence without editing, executing, or silently sampling inputs.

The returned paths are relative to ``output_dir``. Rendering is evidence collection,
not a visual review. A reconstructed Office PDF never certifies Word pagination.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile
from collections import Counter
from typing import Any


NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "v": "urn:schemas-microsoft-com:vml",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
}
W = "{" + NS["w"] + "}"
R = "{" + NS["r"] + "}"
ROLES = {"manuscript", "si", "tables", "figures", "response", "reviewer_comments", "supporting"}
TEXT_SUFFIXES = {".txt", ".md", ".tex", ".qmd", ".csv", ".tsv", ".json", ".yaml", ".yml"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp"}
SUPPORTED_SUFFIXES = TEXT_SUFFIXES | IMAGE_SUFFIXES | {".docx", ".pptx", ".pdf", ".svg"}
MAX_SOURCE_BYTES = 100 * 1024 * 1024
MAX_ZIP_BYTES = 250 * 1024 * 1024
MAX_PAGES = 200
MAX_IMAGE_PIXELS = 80_000_000


class PreparationError(ValueError):
    """Invalid or unsafe input; no review should start."""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative(path: Path, output_dir: Path) -> str:
    return path.relative_to(output_dir).as_posix()


def _gap(result: dict, doc_id: str, code: str, reason: str, severity: str = "high") -> None:
    result["gaps"].append({"id": f"{doc_id}:{code}", "document_id": doc_id,
                           "severity": severity, "reason": reason})


def _xml(data: bytes):
    try:
        from lxml import etree
    except ImportError as exc:
        raise PreparationError("DOCX/PPTX extraction requires lxml") from exc
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False,
                             huge_tree=False, remove_blank_text=False)
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise PreparationError("DTD/entity declarations are not allowed in Office XML")
    try:
        return etree.fromstring(data, parser=parser)
    except etree.XMLSyntaxError as exc:
        raise PreparationError(f"Invalid Office XML: {str(exc)[:180]}") from exc


def _safe_zip(path: Path) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise PreparationError(f"Invalid Office ZIP: {path.name}") from exc
    names = archive.namelist()
    if len(names) > 10000 or sum(x.file_size for x in archive.infolist()) > MAX_ZIP_BYTES:
        archive.close()
        raise PreparationError(f"Office archive exceeds extraction limits: {path.name}")
    if len(names) != len(set(names)):
        archive.close()
        raise PreparationError(f"Office archive has duplicate entries: {path.name}")
    for name in names:
        if name.startswith("/") or ".." in PurePosixPath(name).parts or "\\" in name:
            archive.close()
            raise PreparationError(f"Unsafe Office archive path: {path.name}")
    return archive


def _local_name(node) -> str:
    return node.tag.rsplit("}", 1)[-1] if isinstance(node.tag, str) else ""


def _visible_nodes(node):
    """Visit one AlternateContent branch, never both picture and VML fallback."""
    yield node
    if node.tag == "{" + NS["mc"] + "}AlternateContent":
        choices = node.findall("mc:Choice", NS)
        branch = choices[0] if choices else node.find("mc:Fallback", NS)
        if branch is not None:
            for child in branch:
                yield from _visible_nodes(child)
        return
    for child in node:
        yield from _visible_nodes(child)


def _text(node) -> str:
    pieces: list[str] = []
    for child in _visible_nodes(node):
        if child.tag in {W + "t", "{" + NS["m"] + "}t"}:
            pieces.append(child.text or "")
        elif child.tag == W + "tab":
            pieces.append("\t")
        elif child.tag in {W + "br", W + "cr"}:
            pieces.append("\n")
    return "".join(pieces).strip()


def _word_children(node, local_name):
    """Yield logical Word children, including content-control-wrapped content.

    Content controls may wrap a row, cell, or a paragraph within a cell. Their
    properties are not document content; inspect only the sdtContent branch.
    """
    for child in node:
        if child.tag == W + local_name:
            yield child
        elif child.tag == W + "sdt":
            content = child.find("w:sdtContent", NS)
            if content is not None:
                yield from _word_children(content, local_name)


def _accept_tree(root, view: str) -> tuple[dict, list[str]]:
    """Accept common revisions and explicitly flag unsupported revision semantics."""
    revisions = Counter(_local_name(n) for n in root.iter()
                        if n.tag in {W + x for x in ("ins", "del", "moveTo", "moveFrom")})
    unsupported: set[str] = set()
    special = {"cellIns", "cellDel", "cellMerge", "numberingChange", "tblGridChange"}
    for node in root.iter():
        name = _local_name(node)
        if name in special or (name.startswith("customXml") and "Range" in name):
            unsupported.add(name)
        if node.tag in {W + "ins", W + "del"} and node.getparent() is not None:
            parent = node.getparent()
            if parent.tag == W + "rPr" and parent.getparent() is not None and parent.getparent().tag == W + "pPr":
                unsupported.add("paragraph-mark-revision")

    # Row deletions/insertions are properties, not wrappers around row content.
    drop_row = "del" if view == "accepted" else "ins"
    for row in list(root.iter(W + "tr")):
        if row.find(f"w:trPr/w:{drop_row}", NS) is not None:
            row.getparent().remove(row)

    remove_names = {"del", "moveFrom"} if view == "accepted" else {"ins", "moveTo"}
    unwrap_names = {"ins", "moveTo"} if view == "accepted" else {"del", "moveFrom"}
    for node in list(root.iter()):
        if not isinstance(node.tag, str) or not node.tag.startswith(W):
            continue
        parent = node.getparent()
        if parent is None:
            continue
        name = _local_name(node)
        if name in remove_names:
            parent.remove(node)
        elif name in unwrap_names:
            index = parent.index(node)
            if view == "original":
                for text in node.iter(W + "delText"):
                    text.tag = W + "t"
            for child in list(node):
                parent.insert(index, child)
                index += 1
            parent.remove(node)
        elif name.endswith("PrChange"):
            if view == "original":
                unsupported.add("original-property-restoration")
            parent.remove(node)
        elif name in {"moveFromRangeStart", "moveFromRangeEnd", "moveToRangeStart", "moveToRangeEnd"}:
            parent.remove(node)
    return dict(revisions), sorted(unsupported)


def _relationships(archive: zipfile.ZipFile, part: str) -> dict:
    parent, name = posixpath.split(part)
    rel_path = posixpath.join(parent, "_rels", name + ".rels")
    if rel_path not in archive.namelist():
        return {}
    relationships = {}
    for item in _xml(archive.read(rel_path)):
        target = item.get("Target", "")
        external = item.get("TargetMode") == "External"
        normalized = posixpath.normpath(posixpath.join(parent, target))
        if not external and (normalized.startswith("../") or normalized.startswith("/")):
            raise PreparationError("Office relationship escapes the package")
        relationships[item.get("Id")] = {"target": normalized, "external": external,
                                           "type": item.get("Type", "")}
    return relationships


def _offline_relationships(archive: zipfile.ZipFile) -> tuple[dict[str, bytes], int]:
    """Prevent Office from fetching linked resources while rendering a copied file."""
    from lxml import etree
    rewritten = {}
    removed = 0
    for name in archive.namelist():
        if not name.endswith(".rels"):
            continue
        root = _xml(archive.read(name))
        external = [node for node in root if node.get("TargetMode") == "External"]
        if external:
            for node in external:
                root.remove(node)
            removed += len(external)
            rewritten[name] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    return rewritten, removed


def _image_asset(data: bytes, suffix: str, doc: dict, result: dict, directory: Path,
                 output_dir: Path, locator: str, source_part: str = "") -> None:
    from PIL import Image, UnidentifiedImageError
    number = 1 + sum(a["document_id"] == doc["id"] and a["kind"] == "figure" for a in result["assets"])
    try:
        picture = Image.open(io.BytesIO(data))
        if picture.width * picture.height > MAX_IMAGE_PIXELS:
            raise ValueError("image exceeds pixel limit")
        frames = getattr(picture, "n_frames", 1)
        if frames > MAX_PAGES:
            _gap(result, doc["id"], f"image-{number:03d}-frame-limit",
                 f"Image at {locator} has {frames} frames; only {MAX_PAGES} are prepared")
        for frame in range(min(frames, MAX_PAGES)):
            picture.seek(frame)
            target = directory / f"figure-{number:03d}.png"
            picture.convert("RGBA" if "A" in picture.getbands() else "RGB").save(target)
            result["assets"].append({"id": f"{doc['id']}-figure-{number:03d}", "document_id": doc["id"],
                "kind": "figure", "path": _relative(target, output_dir), "sha256": sha256(target),
                "locator": locator + (f" frame {frame + 1}" if frames > 1 else ""),
                "view": doc["view"], "width": picture.width, "height": picture.height,
                "source_part": source_part, "source_sha256": hashlib.sha256(data).hexdigest(),
                "derived_from_sha256": doc["source_sha256"]})
            number += 1
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        _gap(result, doc["id"], f"image-{number:03d}-unavailable",
             f"Cannot decode active image at {locator} ({source_part or suffix}): {type(exc).__name__}")


def _docx(path: Path, doc: dict, result: dict, directory: Path, output_dir: Path) -> Path:
    from lxml import etree
    blocks = doc["blocks"]
    rewritten: dict[str, bytes] = {}
    roots = {}
    total_revisions: Counter = Counter()
    unsupported: set[str] = set()
    with _safe_zip(path) as archive:
        if "word/document.xml" not in archive.namelist():
            raise PreparationError(f"Missing word/document.xml: {path.name}")
        offline_parts, external_count = _offline_relationships(archive)
        rewritten.update(offline_parts)
        doc["external_relationships_disabled_for_render"] = external_count
        parts = ["word/document.xml"] + sorted(n for n in archive.namelist()
            if re.fullmatch(r"word/(?:header\d+|footer\d+|footnotes|endnotes)\.xml", n))
        for part in parts:
            root = _xml(archive.read(part))
            counts, gaps = _accept_tree(root, doc["view"])
            total_revisions.update(counts)
            unsupported.update(gaps)
            instructions = " ".join(n.text or "" for n in root.iter(W + "instrText"))
            instructions += " " + " ".join(n.get(W + "instr", "") for n in root.iter(W + "fldSimple"))
            if re.search(r"\b(?:INCLUDEPICTURE|INCLUDETEXT|DDEAUTO|DDE|LINK)\b", instructions, re.I):
                _gap(result, doc["id"], f"external-fields-{PurePosixPath(part).stem}",
                     f"Dynamic external fields in {part} are disabled in the offline rendering copy; verify their cached content")
                for instruction in list(root.iter(W + "instrText")):
                    instruction.getparent().remove(instruction)
                for field in root.iter(W + "fldSimple"):
                    field.set(W + "instr", "")
            for chunk in list(root.iter(W + "altChunk")):
                _gap(result, doc["id"], f"altchunk-{PurePosixPath(part).stem}",
                     f"Embedded/imported alternate content in {part} requires an exported PDF; not executed during preparation")
                chunk.getparent().remove(chunk)
            roots[part] = root
            rewritten[part] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        doc["tracked_changes"] = dict(total_revisions)
        doc["accepted_view_complete"] = not unsupported
        if unsupported:
            _gap(result, doc["id"], "unsupported-revisions", "Revision constructs require verification in Word: " + ", ".join(sorted(unsupported)))

        seen_images: dict[str, dict] = {}
        paragraph_number = 0
        table_number = 0
        for part, root in roots.items():
            rels = _relationships(archive, part)
            prefix = "" if part == "word/document.xml" else PurePosixPath(part).stem + ":"
            local_paragraph_number = 0
            candidates = [n for n in _visible_nodes(root) if n.tag in {W + "p", W + "tbl"}
                          and not any(a.tag in {W + "p", W + "tbl"} for a in n.iterancestors())]
            for element in candidates:
                if element.tag == W + "tbl":
                    table_number += 1
                    locator = f"{prefix}T{table_number:03d}"
                    for row_num, row in enumerate(_word_children(element, "tr"), 1):
                        for col_num, cell in enumerate(_word_children(row, "tc"), 1):
                            cell_text = "\n".join(_text(p) for p in _word_children(cell, "p")).strip()
                            blocks.append({"locator": f"{locator}:R{row_num:03d}:C{col_num:03d}",
                                "text": cell_text, "kind": "table_cell", "table": table_number,
                                "row": row_num, "column": col_num, "part": part})
                            if next(_word_children(cell, "tbl"), None) is not None:
                                _gap(result, doc["id"], f"nested-table-{table_number}-{row_num}-{col_num}",
                                     "Nested table extraction is incomplete at " + locator)
                else:
                    local_paragraph_number += 1
                    if not prefix:
                        paragraph_number += 1
                    locator = f"{prefix}P{(local_paragraph_number if prefix else paragraph_number):03d}"
                    style = element.find("w:pPr/w:pStyle", NS)
                    style_name = style.get(W + "val", "") if style is not None else ""
                    content = _text(element)
                    kind = "heading" if style_name.lower().startswith("heading") else "paragraph"
                    if re.match(r"^(?:Figure|Fig\.?|Table)\s+[S\d]", content, re.I):
                        kind = "caption"
                    blocks.append({"locator": locator, "text": content, "kind": kind, "part": part})

                for node in _visible_nodes(element):
                    if node.tag not in {"{" + NS["a"] + "}blip", "{" + NS["v"] + "}imagedata"}:
                        continue
                    rid = node.get(R + "embed") or node.get(R + "id") or node.get(R + "link")
                    relation = rels.get(rid)
                    if not relation:
                        _gap(result, doc["id"], f"missing-image-{len(result['gaps'])}", f"Missing image relationship at {locator}")
                        continue
                    if relation["external"]:
                        _gap(result, doc["id"], f"external-image-{len(result['gaps'])}", f"External image is not fetched at {locator}")
                        continue
                    target = relation["target"]
                    if target in seen_images:
                        seen_images[target]["additional_locators"].append(locator)
                        continue
                    if target not in archive.namelist():
                        _gap(result, doc["id"], f"missing-image-{len(result['gaps'])}", f"Missing media part at {locator}: {target}")
                        continue
                    before = len(result["assets"])
                    _image_asset(archive.read(target), PurePosixPath(target).suffix, doc, result, directory,
                                 output_dir, locator, target)
                    if len(result["assets"]) > before:
                        asset = result["assets"][before]
                        asset["additional_locators"] = []
                        seen_images[target] = asset

        # Link each image anchor to a nearby caption, retaining the original anchor.
        # This is an association hint, never a claim that a numerical plot was read.
        by_locator = {block["locator"]: i for i, block in enumerate(blocks)}
        for asset in result["assets"]:
            if asset["document_id"] != doc["id"] or asset["kind"] != "figure":
                continue
            anchor = by_locator.get(asset["locator"])
            if anchor is None:
                continue
            for block in blocks[anchor + 1:anchor + 4]:
                if block["kind"] == "caption":
                    asset["caption_locator"] = block["locator"]
                    asset["caption"] = block["text"]
                    break
                if block["text"].strip():
                    break

        accepted = directory / ("accepted.docx" if doc["view"] == "accepted" else "original.docx")
        with zipfile.ZipFile(accepted, "w", zipfile.ZIP_DEFLATED) as target:
            for item in archive.infolist():
                target.writestr(item, rewritten.get(item.filename, archive.read(item.filename)))
    doc["prepared_source_path"] = _relative(accepted, output_dir)
    doc["prepared_source_sha256"] = sha256(accepted)
    return accepted


def _pdf(path: Path, doc: dict, result: dict, directory: Path, output_dir: Path,
         render: bool, *, extract_text: bool = True, dpi: int = 120) -> str:
    try:
        import fitz
    except ImportError:
        _gap(result, doc["id"], "pdf-dependency", "PyMuPDF is required to extract/render PDF pages")
        doc["render"] = {"status": "failed", "page_count": 0}
        return ""
    try:
        pdf = fitz.open(path)
        if pdf.needs_pass:
            raise PreparationError(f"Password-protected PDF cannot be reviewed: {doc['source_name']}")
        page_count = len(pdf)
        doc["render"] = {"status": "rendered" if render else "not_requested", "page_count": page_count,
                          "pages_rendered": 0, "pagination_certified": False,
                          "origin": "source_pdf" if extract_text else "reconstructed_office_pdf"}
        text_parts = []
        for index, page in enumerate(pdf):
            text = page.get_text("text")
            text_parts.append(text)
            if extract_text:
                doc["blocks"].append({"locator": f"PAGE{index+1:03d}", "text": text.strip(),
                                      "kind": "page", "page": index + 1})
            if not render or index >= MAX_PAGES:
                continue
            target = directory / f"page-{index + 1:03d}.png"
            estimated_pixels = page.rect.width * page.rect.height * (dpi / 72) ** 2
            if estimated_pixels > MAX_IMAGE_PIXELS:
                _gap(result, doc["id"], f"page-{index+1}-size", f"Page {index+1} exceeds raster pixel limit")
                continue
            pixmap = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
            pixmap.save(target)
            result["assets"].append({"id": f"{doc['id']}-page-{index+1:03d}", "document_id": doc["id"],
                "kind": "page", "path": _relative(target, output_dir), "sha256": sha256(target),
                "locator": f"PAGE{index+1:03d}", "page": index+1, "view": doc["view"],
                "width": pixmap.width, "height": pixmap.height, "derived_from_sha256": doc["source_sha256"]})
            doc["render"]["pages_rendered"] += 1
        pdf.close()
        if render and page_count > MAX_PAGES:
            _gap(result, doc["id"], "page-limit", f"Only {MAX_PAGES} of {page_count} pages were rendered; remaining pages need review")
            doc["render"]["status"] = "partial"
        if render and doc["render"]["pages_rendered"] < min(page_count, MAX_PAGES):
            doc["render"]["status"] = "partial"
        if extract_text and not any(t.strip() for t in text_parts):
            _gap(result, doc["id"], "no-extractable-text", "PDF has no extractable text; rendered images require OCR/manual transcription")
        if not render:
            _gap(result, doc["id"], "pages-not-rendered", "PDF pages were not rendered; visual review coverage is incomplete")
        return "\n".join(text_parts)
    except PreparationError:
        raise
    except Exception as exc:
        _gap(result, doc["id"], "pdf-failed", f"PDF processing failed: {type(exc).__name__}: {str(exc)[:180]}")
        doc["render"] = {"status": "failed", "page_count": 0}
        return ""


def _tokens(text: str) -> Counter:
    normalized = unicodedata.normalize("NFKC", text).casefold().replace("\u00ad", "")
    normalized = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", normalized)
    return Counter(re.findall(r"\w+", normalized))


def _office_render(prepared: Path, doc: dict, result: dict, directory: Path,
                   output_dir: Path, render: bool, dpi: int) -> None:
    if not render:
        doc["render"] = {"status": "not_requested", "page_count": 0, "pagination_certified": False}
        _gap(result, doc["id"], "pages-not-rendered", "Office pages were not rendered; visual review coverage is incomplete")
        return
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        doc["render"] = {"status": "unavailable", "page_count": 0, "pagination_certified": False}
        _gap(result, doc["id"], "renderer-unavailable", "LibreOffice/soffice is unavailable; no Office page rendering was performed")
        return
    pdf_dir = directory / "rendered"
    pdf_dir.mkdir()
    try:
        with tempfile.TemporaryDirectory(prefix="codex-review-lo-") as profile:
            command = [soffice, "-env:UserInstallation=" + Path(profile).as_uri(), "--headless", "--convert-to",
                       "pdf", "--outdir", str(pdf_dir), str(prepared)]
            process = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, timeout=120, check=False)
        pdf = pdf_dir / (prepared.stem + ".pdf")
        (directory / "render.log").write_text(process.stdout or "", encoding="utf-8")
        if process.returncode != 0 or not pdf.is_file() or not pdf.stat().st_size:
            raise RuntimeError(f"renderer exit {process.returncode}; no usable PDF")
        doc["rendered_pdf_path"] = _relative(pdf, output_dir)
        doc["rendered_pdf_sha256"] = sha256(pdf)
        rendered_text = _pdf(pdf, doc, result, directory, output_dir, True, extract_text=False, dpi=dpi)
        (directory / "rendered-text.txt").write_text(rendered_text, encoding="utf-8")
        source = _tokens("\n".join(block["text"] for block in doc["blocks"] if block["kind"] != "speaker_notes"))
        rendered = _tokens(rendered_text)
        missing = sum((source - rendered).values())
        count = sum(source.values())
        ratio = missing / count if count else 0.0
        doc["render"]["text_alignment"] = {"method": "normalized-token-count-coverage", "source_tokens": count,
            "missing_tokens": missing, "missing_fraction": round(ratio, 6), "exact_equivalence_certified": False}
        if missing > 10 and ratio > 0.08:
            _gap(result, doc["id"], "render-text-drift", f"Rendered text is missing {missing}/{count} source tokens ({ratio:.1%}); inspect accepted-view/render drift")
    except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
        doc["render"] = {"status": "failed", "page_count": 0, "pagination_certified": False}
        _gap(result, doc["id"], "render-failed", f"Office rendering failed: {type(exc).__name__}: {str(exc)[:180]}")


def _pptx(path: Path, doc: dict, result: dict, directory: Path, output_dir: Path) -> Path:
    try:
        from pptx import Presentation
        from lxml.etree import XMLSyntaxError
    except ImportError as exc:
        raise PreparationError("PPTX extraction requires python-pptx") from exc
    with _safe_zip(path) as archive:
        offline_parts, external_count = _offline_relationships(archive)
        prepared = directory / "source.pptx"
        with zipfile.ZipFile(prepared, "w", zipfile.ZIP_DEFLATED) as target:
            for item in archive.infolist():
                target.writestr(item, offline_parts.get(item.filename, archive.read(item.filename)))
    doc["external_relationships_disabled_for_render"] = external_count
    try:
        presentation = Presentation(path)
    except XMLSyntaxError as exc:
        # python-pptx parses slide and other package parts independently of
        # _xml(), so normalize its XML failures into the same runner contract.
        raise PreparationError(f"Invalid Office XML in PPTX: {str(exc)[:180]}") from exc
    table_number = 0
    for slide_number, slide in enumerate(presentation.slides, 1):
        for shape_number, shape in enumerate(slide.shapes, 1):
            locator = f"SLIDE{slide_number:03d}:SHAPE{shape_number:03d}"
            if shape.has_text_frame:
                doc["blocks"].append({"locator": locator, "text": shape.text, "kind": "slide_text", "slide": slide_number})
            if shape.has_table:
                table_number += 1
                for row_number, row in enumerate(shape.table.rows, 1):
                    for column_number, cell in enumerate(row.cells, 1):
                        doc["blocks"].append({"locator": f"{locator}:R{row_number:03d}:C{column_number:03d}",
                            "text": cell.text, "kind": "table_cell", "row": row_number, "column": column_number,
                            "slide": slide_number, "table": table_number})
            if getattr(shape, "shape_type", None) == 13:
                try:
                    picture = shape.image
                    _image_asset(picture.blob, "." + picture.ext, doc, result, directory, output_dir, locator)
                except (KeyError, ValueError, OSError):
                    _gap(result, doc["id"], f"slide-image-{slide_number}-{shape_number}",
                         f"Linked or unavailable image at {locator} requires an exported slide image")
            if getattr(shape, "shape_type", None) == 6:
                _gap(result, doc["id"], f"grouped-shapes-{slide_number}-{shape_number}",
                     f"Grouped slide shapes require page-image inspection at {locator}", "medium")
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame
            if notes is not None and notes.text.strip():
                doc["blocks"].append({"locator": f"SLIDE{slide_number:03d}:NOTES", "text": notes.text,
                                      "kind": "speaker_notes", "slide": slide_number})
    doc["prepared_source_path"] = _relative(prepared, output_dir)
    doc["prepared_source_sha256"] = sha256(prepared)
    return prepared


def _text_file(path: Path, doc: dict) -> None:
    try:
        content = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise PreparationError(f"Text input is not UTF-8: {path.name}") from exc
    if path.suffix.lower() in {".csv", ".tsv"}:
        for row, values in enumerate(csv.reader(io.StringIO(content), delimiter="\t" if path.suffix.lower() == ".tsv" else ","), 1):
            for column, value in enumerate(values, 1):
                doc["blocks"].append({"locator": f"T001:R{row:03d}:C{column:03d}", "text": value,
                                      "kind": "table_cell", "table": 1, "row": row, "column": column})
    else:
        for line, text in enumerate(content.splitlines(), 1):
            doc["blocks"].append({"locator": f"L{line:04d}", "text": text, "kind": "line", "line": line})


def prepare_bundle(manifest: dict, manifest_dir: Path, output_dir: Path, render: bool = True) -> dict:
    """Extract every listed input and return auditable evidence plus coverage gaps.

    Raise PreparationError before extracting anything when manifest input is invalid.
    The caller must provide a fresh output directory; existing evidence is not replaced.
    """
    if not isinstance(manifest, dict) or type(manifest.get("schema_version")) is not int or manifest.get("schema_version") != 1:
        raise PreparationError("manifest schema_version must be 1")
    if not isinstance(manifest.get("bundle_id"), str) or not manifest["bundle_id"].strip():
        raise PreparationError("manifest bundle_id must be a non-empty string")
    specs = manifest.get("documents")
    if not isinstance(specs, list) or not 1 <= len(specs) <= 200:
        raise PreparationError("manifest documents must contain 1 to 200 entries")
    ids: set[str] = set()
    sources: list[tuple[dict, Path]] = []
    for spec in specs:
        if not isinstance(spec, dict) or not isinstance(spec.get("id"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", spec["id"]):
            raise PreparationError("document id must be a simple unique identifier")
        if spec["id"].casefold() in ids:
            raise PreparationError(f"Duplicate document id: {spec['id']}")
        ids.add(spec["id"].casefold())
        if spec.get("role") not in ROLES:
            raise PreparationError(f"Unsupported document role: {spec.get('role')}")
        if spec.get("view", "accepted") not in {"accepted", "original"}:
            raise PreparationError("document view must be accepted or original")
        if not isinstance(spec.get("path"), str) or not spec["path"]:
            raise PreparationError(f"Missing path for {spec['id']}")
        source = (Path(manifest_dir) / spec["path"]).resolve()
        if not source.is_file():
            raise PreparationError(f"Source file not found: {source.name}")
        if source.suffix.lower() not in SUPPORTED_SUFFIXES:
            raise PreparationError(f"Unsupported source format: {source.suffix}")
        if source.stat().st_size > MAX_SOURCE_BYTES:
            raise PreparationError(f"Source exceeds {MAX_SOURCE_BYTES} bytes: {source.name}")
        sources.append((spec, source))
    output_dir = Path(output_dir).resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise PreparationError("output_dir must be empty to prevent stale evidence")
    output_dir.mkdir(parents=True, exist_ok=True)
    dpi = manifest.get("render_dpi", 120)
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 72 <= dpi <= 300:
        raise PreparationError("render_dpi must be an integer from 72 to 300")
    result: dict[str, Any] = {"schema_version": 1, "bundle_id": manifest["bundle_id"],
                              "documents": [], "assets": [], "gaps": []}
    for index, (spec, source) in enumerate(sources, 1):
        directory = output_dir / f"{index:03d}-{spec['id']}"
        directory.mkdir()
        doc = {"id": spec["id"], "role": spec["role"], "source_name": source.name,
               "source_sha256": sha256(source), "source_size_bytes": source.stat().st_size,
               "version": spec.get("version"), "view": spec.get("view", "accepted"),
               "blocks": [], "render": {"status": "not_applicable", "page_count": 0}}
        result["documents"].append(doc)
        suffix = source.suffix.lower()
        if suffix == ".docx":
            prepared = _docx(source, doc, result, directory, output_dir)
            _office_render(prepared, doc, result, directory, output_dir, render, dpi)
        elif suffix == ".pptx":
            prepared = _pptx(source, doc, result, directory, output_dir)
            _office_render(prepared, doc, result, directory, output_dir, render, dpi)
        elif suffix == ".pdf":
            local = directory / "source.pdf"
            shutil.copyfile(source, local)
            doc["prepared_source_path"] = _relative(local, output_dir)
            doc["prepared_source_sha256"] = sha256(local)
            _pdf(local, doc, result, directory, output_dir, render, dpi=dpi)
        elif suffix in IMAGE_SUFFIXES:
            _image_asset(source.read_bytes(), suffix, doc, result, directory, output_dir, "IMAGE001")
            doc["render"] = {"status": "source_image", "page_count": 0}
        elif suffix == ".svg":
            _gap(result, doc["id"], "svg-raster-required", "SVG is not executed or rasterized; provide a PNG/PDF export for visual inspection")
            doc["render"] = {"status": "unavailable", "page_count": 0}
        else:
            _text_file(source, doc)
        if sha256(source) != doc["source_sha256"]:
            raise PreparationError(f"Source changed during preparation: {source.name}; restart with a stable snapshot")
        blocks_path = directory / "blocks.json"
        text_path = directory / "extracted.txt"
        blocks_path.write_text(json.dumps(doc["blocks"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        text_path.write_text("\n\n".join(f"[{b['locator']}] {b['text']}" for b in doc["blocks"]) + "\n", encoding="utf-8")
        doc["text_path"] = _relative(text_path, output_dir)
        doc["blocks_path"] = _relative(blocks_path, output_dir)
    (output_dir / "bundle.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result
