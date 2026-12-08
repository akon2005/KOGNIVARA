# KOGNIVARA — Design System

> **"Kognivara Enterprise"** — a neutral, layered, professional interface.
> Cool-neutral surfaces, charcoal ink, and a single deep-green brand accent.
> Solid panels, restrained shadows, and plain language. No glass, no neon
> gradients, no animated decoration.

This document describes the tokens and component classes defined in
`frontend/src/index.css`. All styling flows through CSS custom properties, so
Light and Dark share one component layer.

---

## 1. Principles

- **Human first.** Labels and copy read like a colleague wrote them, not a
  press release. Prefer "Ask a question" over "Query the intelligence layer".
- **Neutral canvas, one accent.** Surfaces and text are neutral grays; green is
  reserved for the brand, primary actions, and active states. Gold (`--deco`)
  is reserved for small emphasis, never for large fills.
- **Layered depth.** White raised surfaces sit on a softly tinted canvas;
  recessed areas use `--surface-2`. Depth comes from layout, spacing, and a
  single soft shadow — not blur, glow, or motion.
- **Honest states.** Loading, empty, error, and success states are explicit and
  plainly worded. Nothing pretends to work.
- **Accessible.** WCAG-minded contrast, visible focus rings, keyboard
  reachable controls, reduced-motion support.

---

## 2. Color tokens

Defined on `:root` (Light) and `.dark` (Dark). Components reference the
token, never a raw hex value.

### Surfaces & lines
| Token | Light | Dark | Use |
|-------|-------|------|-----|
| `--app-bg` | `#F6F7F9` | `#0E1116` | Page background |
| `--surface-1` | `#FFFFFF` | `#161A21` | Panels, cards, inputs |
| `--surface-2` | `#F1F3F5` | `#1C2129` | Recessed areas, hover |
| `--surface-3` | `#FFFFFF` | `#232932` | Elevated menus/drawers |
| `--line` | `#E3E6EA` | `#2A313B` | Default borders |
| `--line-strong` | `#CCD2D9` | `#3A424E` | Hover / stronger borders |

### Ink (text)
| Token | Light | Dark | Use |
|-------|-------|------|-----|
| `--ink` | `#14181D` | `#E8EBF0` | Primary text |
| `--ink-2` | `#535C68` | `#A0A8B4` | Secondary text |
| `--ink-3` | `#868E9A` | `#727B88` | Muted / helper text |

### Accent & status
| Token | Light | Dark | Meaning |
|-------|-------|------|---------|
| `--accent` | `#2E6B4F` | `#5FBF8F` | Primary brand / actions |
| `--accent-2` | `#4F8A6B` | `#8FD4B0` | Secondary green |
| `--intel` | `#2E6E7E` | `#6FB7C9` | Insight / analytics |
| `--deco` | `#B08A4F` | `#D2B48C` | Muted gold emphasis |
| `--success` | `#2E7D53` | `#6FD3A0` | Verified / success |
| `--warning` | `#B26B1E` | `#E0B072` | Caution |
| `--danger` | `#B4402F` | `#E58579` | Destructive / removed |
| `--info` | `#2E6F8E` | `#7FB6D6` | Informational |

Each accent also exposes an `*-rgb` triplet (e.g. `--accent-rgb`) for
alpha composition: `rgb(var(--accent-rgb) / 0.12)`.

### Shadows
- `--shadow-soft` — resting panels.
- `--shadow-lift` — menus, popovers, drawers.

---

## 3. Typography

| Token | Family | Use |
|-------|--------|-----|
| `--font-display` | Manrope → Inter | Headings, metric values |
| `--font-sans` | Inter | Body, UI |
| `--font-mono` | JetBrains Mono | IDs, code, `mono-label` |

- Base body: 14px / 1.55.
- Headings use `letter-spacing: -0.02em` for a calm, compact feel.
- `.metric-value` uses tabular figures for aligned numbers.
- `.mono-label` is the small uppercase caption used above grouped content.

---

## 4. Radius & spacing

| Token | Value |
|-------|-------|
| `--radius-sm` | 6px |
| `--radius-md` | 8px |
| `--radius-lg` | 11px |
| `--radius-xl` | 14px |

Layout uses Tailwind's spacing scale. Content is centered with a readable
max-width; dense tables scroll rather than shrink text.

---

## 5. Component classes

### Surfaces
- `.panel` — primary card surface (surface-1 + hairline + soft shadow).
- `.panel-flat` — recessed card (surface-2, no shadow).
- `.panel-elevated` — popovers, command palette, menus.
- `.hairline`, `.divider` — separators.
- `.subtle-grid` — faint dotted background for the graph canvas only.

### Buttons
- `.btn` — base, neutral.
- `.btn-primary` — solid green primary action.
- `.btn-quiet` — borderless low-emphasis.
- `.btn-danger` — destructive.
- `.btn-sm` / `.btn-lg` — size variants.
- `.btn-aurora` — **legacy alias**, now renders as a solid primary. Retained so
  older pages do not break.
- `.icon-btn` / `.icon-btn-sm` — square icon controls.

### Form controls
- `.field` — input/select/textarea; hover and focus states built in.
- `.field-label`, `.field-hint` — label and helper text.

### Status & labels
- `.badge` with `.badge-accent` / `-intel` / `-success` / `-warning` / `-danger`.
- `.tag` — compact keyword chip.
- `.mono-label` — uppercase mono caption.

### Navigation
- `.nav-item` — sidebar link; active state via `[aria-current="page"]`.
- Active pill uses the accent at low alpha with a hairline border.

### Content
- `.markdown` — styled rendered answers and reports.

### Motion
- `.fade-in`, `.slide-up`, `.pulse-soft`, `.spin`, `.skeleton`.
- All are suppressed under `prefers-reduced-motion: reduce`.

### Legacy aliases (kept for compatibility)
- `.aurora-text` → accent-colored text.
- `.aurora-gradient` / `.brand-gradient` → restrained green gradient (logo
  mark only).
- `.text-gradient` → solid ink.
- `.spotlight-surface` / `.panel-glow` → no-op / subtle border only.

---

## 6. Motion components

`frontend/src/components/motion.tsx` exposes the page wrappers used across
screens:

- `PageTransition` — gentle fade/slide between routes.
- `StaggerGroup` / `StaggerItem` — subtle list entrance.
- `MagneticWrap` — **neutralised** (renders a plain `div`).
- `SpotlightPanel` — renders a `.panel`; no pointer spotlight.
- `IntelligenceOrbit` — static SVG mark.

New work should prefer plain `.panel` and CSS transitions; the motion wrappers
exist only to keep older pages building.

---

## 7. Accessibility

- Global `:focus-visible` ring in the accent color, 2px, offset 2px.
- Skip-to-content link (`.skip-link`) targeting `#main-content`.
- Menus and disclosures set `aria-expanded`; icon-only controls set `aria-label`.
- Navigation and breadcrumb are labelled landmarks.
- Reduced-motion media query disables non-essential animation.

---

## 8. Theming

Theme preference is `light | dark | system`, stored in the Zustand auth store.
The active theme is applied as the `.dark` class on the document root; `system`
follows `prefers-color-scheme`. Because every component reads CSS variables,
no per-component theme branching is required.
