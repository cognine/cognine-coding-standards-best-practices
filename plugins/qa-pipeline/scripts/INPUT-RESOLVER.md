# Shared input resolver, URL/browser protocol and evidence rules

**Ownership.** Input extraction (registration, resolving, fetching, parsing, artifact-level classification, status and lineage) is its own phase, performed by the backend when an input is registered. It happens once per input per run; the result is the run's extracted-input artifact, and every skill, Requirements Discovery included, reads that artifact and never extracts the source. `qa_core.py resolve` is the standalone form of that phase (for an individual skill with no run, and for checking an input).

Every QA skill gets its inputs here. No skill parses files, and no skill requires a particular file name or a JSON file.

## 1. Resolve (any file, folder, URL or pasted text)
```
python "${CLAUDE_PLUGIN_ROOT}/scripts/qa_core.py" resolve <input> [<input> ...] --out <the run's output folder>
```
The output is a **short summary per input** (id, name, format, artifactType, status, limitations, alternatives) plus the path of the full normalized file. Show the user only the summary (file name, type, extraction status). The full content stays in the normalized file (no cache is kept); **do not read it whole**: read it selectively with `outline`, `view` and `slice` (section 3), so large inputs never fill the context. Each summary says how much was really obtained (`retrieval`: COMPLETE, PARTIAL = say what was missed, METADATA_ONLY = nothing read, AUTH_REQUIRED = sign-in or credential, PERMISSION_DENIED, INACCESSIBLE, UNSUPPORTED) and whether an earlier extraction was reused (`cacheStatus`).

| Status | Meaning | What to do |
|---|---|---|
| `EXTRACTED` | text/table/structure was read | use it; limitations (for example PDF page numbers approximate) are stated in the report |
| `NEEDS_VISUAL_ANALYSIS` | raster image or text-less design: nothing was extracted | look at the image yourself (Read the file), classify what is visible with the evidence classes below; state it was analysed visually |
| `BROWSER_REQUIRED` | a URL: classified only, **not opened** | follow section 2 |
| `UNSUPPORTED` / `ERROR` | cannot be parsed (legacy .xls/.doc/.vsd, `.fig`, `.bmpr`, corrupt, encrypted, empty) | report the limitation and offer the listed `alternatives`; never guess the content |

Several inputs can be mixed in one call. The user selects which resolved inputs a skill uses; a file the user did not select is not used.
Artifact types are detected from content (`requirements`, `user-stories`, `specification`, `test-cases`, `test-data`, `playwright-tests`, `execution-results`, `ui-design`, `architecture`, `document`). If detection is wrong, the user states the type: `path::type` on any `qa_core.py` command.

### Supported formats (what is actually implemented)
| Group | Formats | Notes |
|---|---|---|
| Data | JSON, CSV/TSV, XLSX/XLSM | sheet and row references; header row is found even when a title row precedes it; multi-row test cases (Azure DevOps export) are grouped |
| Documents | DOCX, TXT, Markdown, XML, HTML, PPTX | DOCX/MD section headings and PPTX slide numbers are the references (DOCX has no stored page numbers) |
| PDF | text PDFs | full extraction needs the optional `pypdf`; without it a basic extractor runs and says page numbers are approximate; scanned PDFs → `NEEDS_VISUAL_ANALYSIS` |
| Diagrams | draw.io (`.drawio`, plain and compressed), VSDX, SVG text | components, connections, boundaries; a connection is visual only |
| Images | PNG, JPG/JPEG, GIF, WebP | registered (size, hash) and analysed visually; nothing is extracted by code |
| Code | Playwright `.ts`/`.js` | test titles |
| API descriptions | OpenAPI/Swagger JSON, and YAML when `pyyaml` is installed | one unit per operation (path and method), parameters, request fields, responses |
| Remote sources | public pages and direct file links (downloaded); Jira, Confluence, Azure DevOps, Figma, SharePoint, OneDrive (read in the user's signed-in Claude-in-Chrome session; no token is ever used) | `BROWSER_REQUIRED` until the page is read in the browser (UI-AND-URLS.md, sections 1 and 4) |
| Not parsed | `.xls` (needs optional `xlrd`), `.doc`, `.ppt`, `.vsd`, `.fig`, `.bmpr` | `UNSUPPORTED` with alternatives |

## 2. Links, images, mockups and diagrams
If ANY input is a link, an image, a screenshot, a mockup, a prototype or a diagram, read `${CLAUDE_PLUGIN_ROOT}/scripts/UI-AND-URLS.md` FIRST (browser protocol, status ladder, evidence classes, architecture diagrams). If an input is a remote link that needs credentials, a retrieval failed, inputs are edited, or a potential conflict is reported, read `${CLAUDE_PLUGIN_ROOT}/scripts/SOURCES.md`. Otherwise neither is needed.

## 3. Reading inputs selectively (all skills, E2E)
Never load a whole large input. Use the input's id (`IN-001`, from the run) or its path:
```
qa_core.py outline <input>... [--file <run.json>]                    sections, counts, approximate size (no content)
qa_core.py view <input>... --skill <skill-id> [--budget CHARS]       what this skill needs, within a budget
qa_core.py slice <input> --section "<key>" [--from N] [--max CHARS]  one section, bounded, with source references
```
Start with `view`: every critical requirement, criterion, constraint and dependency is always included; what it left out is listed (`omitted`, decoded by `omittedFields`; fetch one section with `sliceCommand`): fetch only what the task needs. `BUDGET_INSUFFICIENT` = the critical content alone does not fit: raise `--budget` to `requiredChars`, or read the critical units page by page with `slice <input> --critical --max N` (follow `next`); never work from a silently shortened input. `unclassified: true` = nothing could be identified as a requirement: use outline and slice, and say so. Token figures are estimates (characters / 4); the exact count is `null`. Keep each `ref` on everything you cite. If `resolve` reports `timing.exhausted: true`, the retrieval time limit was reached: say which inputs (`timing.unfinished`) were not read and that the result is partial.

## 4. Output, state and approval rules (all skills)
- Outputs go into the day folder of the day the run STARTED, `<project root>/outputs/<Mon-YYYY>/<DD-Mon>/` (for example `outputs/Dec-2026/16-Dec/`; month names are fixed English abbreviations; a run that passes midnight stays in its first day's folder; no per-run folder; the plugin lists runs and reports newest first): the skill's JSON response, `run_<time>_<id>.json` (the one canonical record), `QA-Run-Report_<time>_<id>.xlsx` (the one workbook), CSV, Markdown or Word copies of each skill's output (when chosen for the run: one per completed skill and format, written as the skill completes) and, for Playwright, one zip. Create it with `qa_core.py workflow create --root <project root> ...` (its answer names `outputDir`: always write to that folder, never to `outputs/` itself). The active-run pointer stays at `outputs/.active-run.json`. Runs written before this layout sit directly in `outputs/`; `qa_core.py migrate-outputs --root <project root>` shows how they would move, and with `--apply` moves them (backup of the run records first, paths in the run and traceability records updated, skill outputs never edited, refused while a run is open and active). Deliverables carry `_YYYY-MM-DD_HH-mm-ss` names; nothing existing is overwritten; sources are never modified.
- Workflow state lives in the backend (`qa_core.py workflow ...`, states NOT_STARTED, IN_PROGRESS, WAITING_FOR_USER, COMPLETED, SKIPPED, CANCELLED, STOPPED, FAILED). A displayed prompt is WAITING_FOR_USER, never COMPLETED.
- Approval is the Approve button for the exact artifact shown, recorded by the backend with the session user (no name is typed). Go Ahead, Skip, silence, a generated file or a name containing "approved" is never approval.

