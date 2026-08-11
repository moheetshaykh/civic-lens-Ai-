---
name: CivicLens
colors:
  surface: '#faf8ff'
  surface-dim: '#d2d9f4'
  surface-bright: '#faf8ff'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f2f3ff'
  surface-container: '#eaedff'
  surface-container-high: '#e2e7ff'
  surface-container-highest: '#dae2fd'
  on-surface: '#131b2e'
  on-surface-variant: '#434655'
  inverse-surface: '#283044'
  inverse-on-surface: '#eef0ff'
  outline: '#737686'
  outline-variant: '#c3c6d7'
  surface-tint: '#0053db'
  primary: '#004ac6'
  on-primary: '#ffffff'
  primary-container: '#2563eb'
  on-primary-container: '#eeefff'
  inverse-primary: '#b4c5ff'
  secondary: '#006591'
  on-secondary: '#ffffff'
  secondary-container: '#39b8fd'
  on-secondary-container: '#004666'
  tertiary: '#943700'
  on-tertiary: '#ffffff'
  tertiary-container: '#bc4800'
  on-tertiary-container: '#ffede6'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#dbe1ff'
  primary-fixed-dim: '#b4c5ff'
  on-primary-fixed: '#00174b'
  on-primary-fixed-variant: '#003ea8'
  secondary-fixed: '#c9e6ff'
  secondary-fixed-dim: '#89ceff'
  on-secondary-fixed: '#001e2f'
  on-secondary-fixed-variant: '#004c6e'
  tertiary-fixed: '#ffdbcd'
  tertiary-fixed-dim: '#ffb596'
  on-tertiary-fixed: '#360f00'
  on-tertiary-fixed-variant: '#7d2d00'
  background: '#faf8ff'
  on-background: '#131b2e'
  surface-variant: '#dae2fd'
typography:
  display-lg:
    fontFamily: Plus Jakarta Sans
    fontSize: 48px
    fontWeight: '700'
    lineHeight: 60px
    letterSpacing: -0.02em
  headline-lg:
    fontFamily: Plus Jakarta Sans
    fontSize: 32px
    fontWeight: '600'
    lineHeight: 40px
    letterSpacing: -0.01em
  headline-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
  headline-sm:
    fontFamily: Plus Jakarta Sans
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
  body-lg:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: '400'
    lineHeight: 28px
  body-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  body-sm:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
  label-md:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '500'
    lineHeight: 20px
    letterSpacing: 0.05em
  label-sm:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 16px
  headline-lg-mobile:
    fontFamily: Plus Jakarta Sans
    fontSize: 28px
    fontWeight: '600'
    lineHeight: 36px
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  unit: 4px
  gutter: 24px
  margin: 32px
  container-max: 1280px
  stack-sm: 8px
  stack-md: 16px
  stack-lg: 32px
---

## Brand & Style

The design system is engineered to project institutional reliability and technological modernism. It balances the authoritative nature of government infrastructure with the approachability of an AI-powered portal. The visual style is **Corporate / Modern**, prioritizing clarity, accessibility, and high information density without clutter.

The target audience ranges from concerned citizens to city planners and technical contractors. To foster trust, the UI utilizes a wide, airy layout with a focus on systematic organization. Every interaction is designed to feel deliberate and secure, using a palette that signals stability and a "neutral-positive" emotional response.

## Colors

The palette is anchored by a foundational **Deep Slate Blue** for primary actions and navigational landmarks. **Sky Cyan** serves as the secondary/action color, specifically reserved for interactive affordances, links, and focus states.

Status and severity indicators utilize high-chroma tones to ensure immediate recognition. For UI elements like badges or table rows, these severity colors should be paired with a 10% opacity background tint of the same hue to maintain legibility while providing clear categorization. Background surfaces use a cool-toned slate to reduce eye strain during prolonged administrative use.

## Typography

The typography strategy employs a pairing of **Plus Jakarta Sans** for expressive headings and **Inter** for utilitarian UI and body text. 

- **Headings:** Utilize SemiBold (600) for a structured, professional hierarchy. Display sizes use tighter letter-spacing for a modern, "compact" editorial feel.
- **Body & Data:** Inter is used for its exceptional legibility in data-heavy environments. 
- **UI Labels:** Medium (500) weight is the standard for labels, ensuring they stand out against body text without needing excessive scale. Small labels may use all-caps for distinct categorization in sidebars or meta-data blocks.

## Layout & Spacing

The design system follows a **Fixed Grid** model on desktop, centered within a 1280px container to ensure readability of long-form reports and data tables. It utilizes a 12-column system with a 24px gutter. 

**Responsive Behavior:**
- **Desktop (1024px+):** 12 columns, 32px margins. Sidebars are fixed at 280px.
- **Tablet (768px - 1023px):** 8 columns, 24px margins. Sidebars collapse into a drawer or top-tab navigation.
- **Mobile (<767px):** 4 columns, 16px margins. Cards stack vertically and full-bleed patterns are used for primary actions.

Vertical rhythm is strictly 4px-based, with standard component spacing following a `stack-md` (16px) pattern to keep the interface feeling dense but structured.

## Elevation & Depth

Visual hierarchy is managed through **Tonal Layering** and **Ambient Shadows**. 

- **Level 0 (Background):** #F8FAFC. The lowest layer where all cards sit.
- **Level 1 (Cards/Surfaces):** #FFFFFF. Uses a 1px solid border (#E2E8F0) and a very soft, diffused shadow (Offset: 0 1px, Blur: 3px, Opacity: 0.05) to distinguish from the background.
- **Level 2 (Popovers/Modals):** These surfaces use a more pronounced shadow (Offset: 0 10px, Blur: 20px, Opacity: 0.1) and a slightly darker 1px border.

Shadows should never be pure black; they are tinted with the Primary Blue hue to maintain the cool, professional aesthetic. Interactive elements shift elevation on hover by increasing the shadow's spread and tightening the border color.

## Shapes

The shape language is consistently **Rounded**, using a 0.5rem (8px) base radius for standard components like input fields and buttons. 

- **Base (rounded):** 8px (Buttons, Inputs, Small Cards).
- **Large (rounded-lg):** 16px (Main Dashboard Cards, Containers).
- **Extra Large (rounded-xl):** 24px (Hero sections, Large Modals).

Circular/Pill shapes are reserved exclusively for status badges and tags to distinguish them from interactive buttons.

## Components

- **Buttons:** Primary buttons use #2563EB with white text. Secondary/Action buttons use #0EA5E9. On hover, buttons should darken by 10% and increase shadow depth. All buttons use 8px rounded corners.
- **Input Fields:** 1px border (#CBD5E1) with a white background. On focus, the border color changes to #0EA5E9 with a 3px soft outer glow (ring).
- **Status Badges:** Use a pill-shape (full rounding). Text color should be the full-strength severity color, while the background is that color at 10% opacity.
- **Cards:** 1px border (#E2E8F0) with 16px rounded corners. Header sections within cards should have a subtle 1px bottom border to separate title information from content.
- **Lists:** Table rows and list items should feature a subtle hover state (#F1F5F9) and maintain a 16px padding on all sides for touch-friendly targets.
- **AI Insights:** Specialized components (like AI summaries) should feature a subtle gradient border using the Primary to Secondary color transition to denote "active" intelligence.