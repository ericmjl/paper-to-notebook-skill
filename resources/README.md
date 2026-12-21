# resources/

Reference documents the agent should **read** while planning or building a notebook—not large blobs to paste into every output.

**Contents:**

- [`explanation-levels.md`](explanation-levels.md): explaining the paper's main point at five prerequisite-defined levels, using only the paper: the spine and one-line summary, profiles, the term and simplification ledgers, a quote check, and tested marimo cells. The ladder renders with `ExplainLevels`.
- [`explain_levels.md`](explain_levels.md): `ExplainLevels` anywidget contract — trait schema, single-ladder and shared-picker usage, PEP 723 deps. Demo notebook: [`explain_levels_example.py`](explain_levels_example.py).
- [`field-maturity.md`](field-maturity.md): classifying established vs. emergent vs. interdisciplinary fields; vocabulary onboarding components; runtime literature-sampling procedure.
- [`field-maturity-research-notes.md`](field-maturity-research-notes.md): auditable API sampling for Bayesian/MCMC, LLM agents, and scRNA-seq integration.
- [`examples/`](examples/): a complete example ladder and level-matched quiz for a real paper (UMAP); field-maturity notebook mocks (`field-maturity-*.md`).
- [`dynamic_figure_annotation.md`](dynamic_figure_annotation.md): when figure walkthroughs are included, an annotated walkthrough for every main-text figure, gathered into one `mo.ui.tabs` (one tab per figure) inside a `wigglystuff.FloatingPanel`, with a self-verification workflow (100×100 percentage slice grid, ink/color-channel segment isolation, visual crosshair audit contact sheet, and `FigureAnnotatorWidget`). Boxes mark the kernels of results the paper's text discusses — not axis labels.
- [`figure_annotator_widget.py`](figure_annotator_widget.py): reusable `FigureAnnotatorWidget` (`anywidget.AnyWidget`) with Just-In-Time (JIT) hover spotlights, color-matched explanation badges, click-box-to-jump-to-step navigation, and original figure caption display.
- [`figure_annotator_example.py`](figure_annotator_example.py): standalone runnable Marimo notebook demonstrating `FigureAnnotatorWidget` across all panels of Figure 1 (Panels A–C) and Figure 2 (Transient Absorption & Inset Quantum Yield) from an open-access TADF photocatalysis paper (PMC13643228).
- [`method_diagrams.md`](method_diagrams.md): drawing the paper's method as a hand-drawn ELK Mermaid flowchart whose detail follows the reader's explanation level: stage-graph data, one view per level, readability rules, and a visual check.
- [`final-quiz.md`](final-quiz.md): what to ask in the end-of-notebook quiz when that component is included, and how to use the `PaperQuiz` widget in `assets/`. Includes the option-length rule: the correct answer must not be the longest option in every question.
- [`notebook_banner.md`](notebook_banner.md): the banner cell that opens every generated notebook — what goes in it, gradient and hover styling, marimo footguns, and the `data-p2n-banner` marker the validator looks for.
- [`zotero.md`](zotero.md): taking the paper from the user's local Zotero library with `scripts/zotero_fetch.py`: setup, steps, and what must stay out of a shared notebook.
- [`tangle_latex_example.py`](tangle_latex_example.py): standalone runnable marimo notebook demonstrating `TangleLatex` (wigglystuff) on the Gaussian density: draggable μ and σ, live Plotly curve, `hide_code=True`. Open with `uvx marimo edit --sandbox resources/tangle_latex_example.py`.

Marimo widget patterns and pitfalls live in the installed skill [`.agents/skills/marimo-notebook-patterns/`](../.agents/skills/marimo-notebook-patterns/SKILL.md), not here.

**Planned contents:**

- Pedagogy notes: pacing, prerequisites, check-for-understanding patterns.
- **TODO:** `learning-path-template.md` for Phase 2 planning.
- Notes on pairing with the hackathon *Visual LaTeX* idea for equation visualization. In-notebook, key equations use `TangleLatex` (see [`tangle_latex_example.py`](tangle_latex_example.py)).

Add short, focused markdown files here as collaborators contribute them.
