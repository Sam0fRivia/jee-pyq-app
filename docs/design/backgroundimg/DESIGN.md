---
name: Azure Fragment
colors:
  surface: '#111417'
  surface-dim: '#111417'
  surface-bright: '#37393d'
  surface-container-lowest: '#0c0e12'
  surface-container-low: '#191c1f'
  surface-container: '#1d2023'
  surface-container-high: '#282a2e'
  surface-container-highest: '#323539'
  on-surface: '#e1e2e7'
  on-surface-variant: '#c3c5d9'
  inverse-surface: '#e1e2e7'
  inverse-on-surface: '#2e3134'
  outline: '#8d90a2'
  outline-variant: '#434656'
  surface-tint: '#b6c4ff'
  primary: '#b6c4ff'
  on-primary: '#002780'
  primary-container: '#0055ff'
  on-primary-container: '#e3e6ff'
  inverse-primary: '#004dea'
  secondary: '#bdf4ff'
  on-secondary: '#00363d'
  secondary-container: '#00e3fd'
  on-secondary-container: '#00616d'
  tertiary: '#c6c6c7'
  on-tertiary: '#2f3131'
  tertiary-container: '#666868'
  on-tertiary-container: '#e7e7e7'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#dce1ff'
  primary-fixed-dim: '#b6c4ff'
  on-primary-fixed: '#001551'
  on-primary-fixed-variant: '#0039b3'
  secondary-fixed: '#9cf0ff'
  secondary-fixed-dim: '#00daf3'
  on-secondary-fixed: '#001f24'
  on-secondary-fixed-variant: '#004f58'
  tertiary-fixed: '#e2e2e2'
  tertiary-fixed-dim: '#c6c6c7'
  on-tertiary-fixed: '#1a1c1c'
  on-tertiary-fixed-variant: '#454747'
  background: '#111417'
  on-background: '#e1e2e7'
  surface-variant: '#323539'
typography:
  display-xl:
    fontFamily: Anton
    fontSize: 84px
    fontWeight: '400'
    lineHeight: 90%
    letterSpacing: -0.04em
  headline-lg:
    fontFamily: Anton
    fontSize: 48px
    fontWeight: '400'
    lineHeight: 100%
  headline-md:
    fontFamily: Anton
    fontSize: 32px
    fontWeight: '400'
    lineHeight: 110%
  body-lg:
    fontFamily: Hanken Grotesk
    fontSize: 18px
    fontWeight: '400'
    lineHeight: 160%
  body-md:
    fontFamily: Hanken Grotesk
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 150%
  label-caps:
    fontFamily: Space Grotesk
    fontSize: 12px
    fontWeight: '700'
    lineHeight: 100%
    letterSpacing: 0.1em
  button-text:
    fontFamily: Space Grotesk
    fontSize: 14px
    fontWeight: '700'
    lineHeight: 100%
spacing:
  unit: 4px
  container-padding: 2rem
  gutter: 1.5rem
  slant-angle: -6deg
---

## Brand & Style

This design system is built on a foundation of high-energy kineticism and emotional depth. It captures the essence of a modern urban supernatural epic, blending sleek digital interfaces with raw, expressive textures. The brand personality is rebellious, sharp, and deeply stylish, targeting an audience that appreciates high-impact visual storytelling and avant-garde UI.

The aesthetic combines **High-Contrast Glassmorphism** with **Dynamic Geometric Brutalism**. Interfaces are not merely static containers; they are aggressive, slanted, and layered to suggest movement and depth. Expect to see heavy use of diagonal silhouettes, overlapping translucent planes, and sudden bursts of neon-like light against deep, atmospheric voids.

## Colors

The palette is anchored by a void-like **Black (#05070A)**, providing a high-contrast stage for the **Electric Blue (#0055FF)** and **Cyan (#00E5FF)** accents.

- **Electric Blue:** Used for major structural elements, large slanted headers, and primary focus areas. It represents the "energy" of the system.
- **Cyan:** Reserved for high-priority interactions, sharp borders, and thin decorative lines that "slice" through the UI.
- **White:** Used sparingly for critical information and typography to ensure maximum legibility against the dark backgrounds.
- **Glass Effects:** Use semi-transparent layers of Electric Blue (20-40% opacity) with high background blur (20px+) to create the signature depth.

## Typography

Typography in this design system is a weapon. **Anton** is used for all major headers, always set in **Italic** to maintain a sense of forward momentum. Headlines should frequently be tilted at 3-5 degree angles or contained within slanted ribbons.

For body content, **Hanken Grotesk** provides a clean, modern, and highly legible counterpoint to the aggressive headlines. **Space Grotesk** is used for technical labels and UI controls, leaning into the system's digital and futuristic undertones.

**Key Rule:** Never use standard upright weights for headlines; the "slant" is a mandatory brand identifier.

## Layout & Spacing

The layout is defined by **Shattered Geometry**. While a 12-column grid provides the underlying structure, elements should frequently break the grid using CSS transforms or clip-paths.

- **Dynamic Slants:** Containers and section dividers should use a `-6deg` to `-12deg` slant.
- **Overlapping Layers:** Components should rarely sit side-by-side cleanly. Instead, use negative margins to allow elements to overlap, creating a sense of three-dimensional space.
- **Asymmetric Balance:** Heavy visual weight (like a large character illustration or display type) on one side should be balanced by sharp, thin cyan lines or small technical labels on the other.
- **Breakpoints:** On mobile, reduce slant angles to `-3deg` to preserve readable content width while maintaining the "edged" feel.

## Elevation & Depth

Elevation is achieved through **Backdrop Blur** and **Atmospheric Layering** rather than traditional drop shadows.

1.  **Level 0 (Base):** Deep black background with occasional subtle "brush stroke" textures in low-opacity blue.
2.  **Level 1 (Surface):** Dark blue translucent panels (40% opacity) with a heavy `backdrop-filter: blur(24px)`. Borders are 1px solid white at 10% opacity.
3.  **Level 2 (Active):** Electric blue surfaces with glowing cyan outer borders.
4.  **The "Fragment" Effect:** Use high-contrast white inner-shadows (1px, 0px blur) on the top edges of slanted containers to simulate light catching on glass shards.

## Shapes

The shape language is strictly **Sharp and Angular**. Rounded corners are prohibited in this design system.

All containers, buttons, and input fields must use 0px border-radius. To enhance the "stylized" feel, utilize `clip-path` to create trapezoidal shapes or "clipped corners" on boxes. Accents should resemble brush strokes or ink splatters, contrasting the rigid geometry of the UI with organic, chaotic energy.

## Components

### Buttons
Buttons are trapezoidal. The default state is a black fill with a thick Electric Blue border. On hover, the button should "shatter" (a quick flash of Cyan) and invert to a solid Electric Blue fill with white italicized text.

### Cards
Cards use the "Fragment" style: a slanted top edge, glassmorphism background blur, and a thin Cyan stroke on the left side only. Content inside should be aligned to the opposite slant to create visual tension.

### Navigation
The navigation bar is a floating slanted ribbon at the bottom or side of the screen. Links should use the `label-caps` style. The active state is indicated by a Cyan "strike-through" or brush stroke behind the text.

### Input Fields
Fields are simple underlined elements with a sharp 45-degree corner cut on the bottom right. The focus state triggers a Cyan glow that bleeds into the background texture.

### Dynamic Dividers
Instead of horizontal rules, use thin, long triangles or "slash" marks (`////`) to separate sections, alternating between Blue and White.