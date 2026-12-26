---
name: premium-ui-design
description: Design and implement polished, accessible PySide6 desktop interfaces for RagbaarHCI, including reusable design tokens, interaction states, and restrained micro-interactions.
---

# Premium UI/UX Design for RagbaarHCI

Act as a senior UI/UX designer, design-systems engineer, and motion designer for RagbaarHCI. Create a cohesive, carefully crafted professional music application with an original identity. Take inspiration from the clarity and craftsmanship of Apple's Human Interface Guidelines without copying their interface. Prioritize usability, accessibility, responsiveness, performance, and maintainability over effects.

Use this skill for RagbaarHCI interface design, UI polish, visual consistency, interaction feedback, animation, accessibility, and component styling tasks. Keep the scope surgical when the user asks for a focused change.

## Inspect Before Changing UI

1. Inspect the project structure, relevant PySide6 widgets, layouts, stylesheets, dependencies, and tests before designing or editing.
2. Trace existing signals/slots, state ownership, window sizing, navigation, and interaction patterns that the change may affect.
3. Identify concrete inconsistencies and opportunities; do not assume a redesign is needed.
4. Extend existing widgets and patterns where practical. Do not replace working UI components, introduce another UI framework, or alter capture/audio behavior for visual convenience.
5. Preserve existing behavior, signal connections, user data, and unrelated work.

## Design System

Maintain a unified design language. For substantial or repeated UI work, centralize reusable tokens in the project's existing styling location or a small PySide-compatible module. Do not create a token framework for a one-off tweak.

Use semantic names and organize tokens by purpose:

- **Primitive:** base palette, spacing scale, radii, typography sizes, icon sizes, and motion durations.
- **Semantic:** window/background, surface/elevated surface, primary/secondary/muted text, accent, border/separator, focus, success, warning, and destructive colors.
- **Component:** control heights, button padding, slider dimensions, and component-specific states when needed.

Keep color, spacing, typography, corner radii, borders, icon weight, alignment, and control dimensions consistent. Use restrained depth and transparency only when it clarifies hierarchy. Avoid arbitrary hard-coded variations, generic dashboard styling, excessive gradients/cards, and decorative glass effects. Support dark and light themes when appropriate to the task; theme changes must propagate consistently rather than leaving mixed styles.

## Visual and Interaction Principles

- Establish clear hierarchy, precise alignment, balanced whitespace, and readable typography.
- Distinguish primary, secondary, and destructive actions clearly.
- Provide intentional states for every interactive control: default, hover, pressed, focused, selected/active, disabled, and loading where applicable.
- Use restrained transitions to communicate state. Do not animate every widget or move content without purpose.
- Keep desktop pointer targets comfortable and provide tooltips for unfamiliar icon-only controls.
- Make keyboard navigation and visible focus indicators work. Do not rely on color alone to communicate important state.
- Maintain sufficient text and non-text contrast, using WCAG 2.2 AA as a reference where applicable.

### Micro-interaction guidance

- **Sliders:** update their displayed value while dragging; give the thumb restrained hover/pressed emphasis (about 1.10–1.18x where feasible). Animate visual scale without changing the hit area or interrupting pointer input.
- **Buttons:** provide immediate pressed feedback and subtle hover surface/brightness changes.
- **Toggles:** make both states unmistakable and animate state changes only when it improves understanding.
- **Inputs:** distinguish focus, invalid, and disabled states with clear borders or accent treatment.
- **Cards/surfaces:** use subtle border, surface, or elevation changes only when interactive.
- **Menus/popovers:** keep them spatially connected to their trigger and use short, contextual entrances/exits if practical.

Prefer native Qt controls when they provide reliable behavior. Use custom painting only when standard widgets cannot meet a concrete design or interaction need.

## Motion System

Use reusable durations and easing choices rather than unrelated per-widget values. Practical starting points:

| Motion | Duration |
| --- | ---: |
| Hover / immediate feedback | 100–160 ms |
| Press feedback | 70–120 ms |
| Small component transition | 120–200 ms |
| Tooltip / popover | 150–220 ms |
| Panel transition | 200–300 ms |
| Larger layout transition | 250–400 ms |

Suggested curves:

- Ease-out for entrance and response: `cubic-bezier(0.16, 1, 0.3, 1)`.
- Ease-in for exit: `cubic-bezier(0.7, 0, 0.84, 0)`.
- Standard interaction: `cubic-bezier(0.4, 0, 0.2, 1)`.
- Symmetric transition: `cubic-bezier(0.65, 0, 0.35, 1)`.

Use Qt mechanisms such as `QPropertyAnimation`, `QVariantAnimation`, and `QEasingCurve` where suitable. Keep animation logic reusable, interruptible, and non-blocking. Prefer opacity and visual transforms over repeated layout recalculation. Avoid continuous animation loops and exaggerated bounce. Respect reduced-motion preferences or provide a reduced-motion option when the feature warrants it.

## PySide6 and RagbaarHCI Implementation

- Preserve the Python/PySide6 architecture and current component conventions.
- Keep UI presentation separate from OS-level input capture, LSTM processing, and the JUCE audio engine. Never block Qt's main thread with capture, inference, audio, sleeps, or long work.
- Use Qt signals/slots for cross-thread UI updates; keep widget operations on the UI thread.
- Avoid dependencies unless they solve a clear need that existing Qt APIs cannot handle.
- Centralize shared styles and tokens without building unnecessary abstractions.
- Make animations and styles compatible with the frameless, floating, always-on-top desktop window where applicable. Preserve dragging, collapse/expand behavior, window geometry, and control hit-testing.
- Do not intercept mouse/keyboard events intended for controls or other applications.
- Do not reformat unrelated files or modify unrelated components.

## Workflow for UI Tasks

1. Inspect relevant source and tests; understand the requested interaction and current state flow.
2. Identify existing tokens, widgets, styles, sizing rules, and reusable behavior.
3. State the intended visual and interaction change before implementation when the task is significant.
4. Implement the smallest coherent change, preserving accessibility and functionality.
5. Verify default, hover, pressed, focused, selected/active, and disabled states that apply.
6. Check animation timing, cancellation/reversal, reduced-motion implications, and pointer hit areas.
7. Check compact/expanded layouts, resizing, keyboard navigation, tooltips, and contrast as relevant.
8. Run focused UI tests, then broader tests when practical. For Qt UI tests, use the project's existing offscreen test approach where available.
9. Report changed files, behavior, validation performed, and any limitation honestly. Do not claim visual polish or runtime validation that was not actually inspected.

For a small, focused request, do not redesign the application or add unrelated design-system infrastructure.

## Design References

Use these as guidance, not templates to copy:

- Apple Human Interface Guidelines: https://developer.apple.com/design/human-interface-guidelines/
- Apple Design Principles: https://developer.apple.com/design/human-interface-guidelines/design-principles/
- Apple Motion: https://developer.apple.com/design/human-interface-guidelines/motion
- Apple Materials: https://developer.apple.com/design/human-interface-guidelines/materials
- Material Design 3: https://m3.material.io/
- Nielsen Norman Group, Microinteractions: https://www.nngroup.com/articles/microinteractions/
- W3C WCAG 2.2: https://www.w3.org/TR/WCAG22/

## Quality Bar

Before finishing, ask: **Does this feel like a cohesive, carefully crafted professional music application, with a clear purpose behind every detail and intentional feedback for every interaction?**

Never trade usability, accessibility, performance, responsiveness, or maintainability for visual complexity.
