# Keep identity coherent

Read the project's design record and inspect a comparable working screen. Resolve discrepancies against current usage, accessibility and owner constraints. Preserve established navigation and content density while correcting violations at the shared component or token where appropriate. Keep changes scoped. Inspect consumers before altering a shared component.

## Translate decisions into implementation

| Decision | Inspect in the actual product |
|---|---|
| Reading order | First useful object, visual weight, title hierarchy, alignment between adjacent routes, retained context on return |
| Type | Licensed face and fallback, width of long translations, numeral alignment for money and time, distinguishable glyphs and comfortable measure |
| Color and spacing | Semantic surface, text, focus and state tokens, legibility under each theme, alignment and rhythm across sections |
| Composition | Smallest usable view, wider than desktop, intermediate widths and zoom. Keep key information and actions reachable as density changes. |
| Imagery | Focal point across crops, permission, fidelity, alt text and what decision the asset supports |
| Components | Reuse accessible primitives and own the rendered appearance. Document the actual states used, including failure. |

Do not introduce Lucide or a generic replacement pack. Preserve required platform and brand symbols. Draw a small custom SVG family only when the task needs one. Set a shared grid, optical center, stroke, corners, terminals and negative space. Compare small and large versions beside real text, including active, disabled and high-contrast states. Keep visible labels for ambiguous actions. Hide decorative duplicates from assistive technology and give controls meaningful names.

When a product has multiple themes or brands, compare equivalent states in each. Update the canonical design record only for enduring decisions. A component fix belongs in its implementation and regression coverage.
