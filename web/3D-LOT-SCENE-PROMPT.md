# Master prompt: the lot scene

Use this to brief a 3D artist, a Three.js/React-Three-Fiber developer, or an image/video model. It describes the scene on the home page of both sites so that any rebuild — CSS, WebGL or rendered — lands in the same place. The current build is CSS 3D in `web/src/shared/site.css` (`.stage`, `.scene`, `.block`); the data binding is `window.aduScene.update()` in `web/src/shared/site.js`.

## One-line brief

A calm, slightly elevated three-quarter view of a single residential lot — paper-white house, small garage, a new backyard unit in the site's accent colour, one live oak — sitting on a sand-coloured slab that floats above a beige page, lit by soft morning sun from the upper left, in the manner of a Scandinavian architectural model photographed in a studio.

## Subject and story

- One lot, one house, one garage, one new unit, one tree, a street along the front.
- The new unit is the hero. It is the only saturated object. It grows or shrinks when the visitor types a unit size, and turns clay-red when the size breaks a rule.
- Setbacks are shown as a dashed line inset from the lot edge; the unit sits inside it with its rear and side faces close to the line.
- Nothing else moves much. The scene breathes: a slow idle rotation of a few degrees, the tree crown sways, the pointer tilts the whole model a little.

## Camera

- Isometric-leaning three-quarter view. Equivalent to CSS `rotateX(58deg) rotateZ(-34deg)`: the camera looks down at roughly 32° above the ground plane, rotated 34° off the lot's front axis so the front and left faces of every block are visible.
- Mild perspective (CSS `perspective: 1500px`; in Three.js a 28–32° vertical FOV from about 3.5 lot-widths away). Not true orthographic — a little convergence makes it feel photographed.
- The lot fills about 60% of the stage width on desktop; on phones the whole model scales to ~52%.
- Pointer parallax: up to ±8° on X and ±10° on Y, easing back to centre when the pointer leaves. Disabled for touch and for `prefers-reduced-motion`.

## Lighting

- Key light: warm, soft, from upper left and slightly in front (azimuth ~135° from the lot's +x axis, elevation ~50°). Tops are brightest, front faces mid, left faces darkest.
- Fill: cool, very low, from the right, so the dark faces still read as colour rather than black.
- Ambient occlusion: a soft darkening where every block meets the slab (currently a blurred rectangle under each block, `.sh`), and a long diagonal cast shadow from each block toward the lower right (`.cast`, skewed ~38°).
- Ground shadow: the whole slab floats; a large, soft, dark ellipse 70px below it anchors it to the page.
- Specular: almost none. Matte paper, matte sand, one faint sheen on the tree crown.

## Materials and colours

| Object | Material | Colour |
|---|---|---|
| Page behind the model | beige paper with three soft tinted light blooms | `#f5f3ee`; blooms in the site accent-soft and clay `#d9b08c` at ~25% |
| Lot slab | sand-coloured matte board with a faint 40px drafting grid | top `#ece6d8 → #d9d1bd`, front edge `#d2c9b6 → #bfb5a0`, side edge `#c7bda9 → #b3a893` |
| Street | darker strip with a dashed centre line | `rgba(23,25,28,.16)` |
| Driveway | lighter strip from garage to street | `#ddd5c3 → #d3cab6` |
| House | paper-white matte block with a slightly inset lighter roof plane, four windows and a door on the front face | top `#fbfaf7`, front `#e4dfd5`, side `#cfc8bb` |
| Garage | same family, smaller, one wide door | top `#f1ede4`, front `#ddd7cc`, side `#c9c2b5` |
| New unit (hero) | matte block in the site accent | California: top = accent at 22% on white, front at 55%, side at 80% on near-black, from `#2c6e7f`. Austin: same recipe from `#3b5a77` |
| New unit, over limit | clay red | top `#f3d9d2`, front `#d9937f`, side `#a9573f` |
| Tree | sphere crown on a short trunk, with a soft shadow on the slab | crown radial `#d3dfbf → #8aa46f → #5f7a4a → #4b6239`, trunk `#8a6a4a` |
| Setback line | thin dashed dark line on the slab | `rgba(23,25,28,.32)`, 1.5px, 7/5 dash |
| Labels | small white chips on the slab reading "4 ft rear", "4 ft side", "front setback: the city's" (CA) or "5 ft at the alley", "5 ft side", "15 ft front" (Austin) | white at 75%, ink text |
| Unit tag | a floating frosted chip above the unit with the size, e.g. "900 sq ft", and "· over" when over | glass, ink text |

## Geometry (model units: 1 px ≈ 0.35 ft; the slab is 440 × 340)

- Slab: 440 × 340 × 22 high. Setback inset: 44 top (rear), 36 sides, 60 bottom (front). Street: a 12-high strip 36 below the front edge.
- House: 190 × 120 footprint, 56 high, at (110, 160). Roof inset 6.
- Garage: 70 × 70 footprint, 40 high, at (320, 210). Driveway 60 × 60 from the garage to the street.
- New unit: default 120 × 80 footprint, 50 high, at (24, 64) — the rear-left corner inside the setback. Size is data-driven: footprint area = slab area × clamp(unit ÷ lot, 0.04, 0.42) × 0.9, with a 3:2 aspect, capped at 300 × 150.
- Tree: 64-diameter crown, centre at (362, 102), crown lifted 36 above the slab, trunk 8 wide.
- Corner radius: none. Everything is square-edged. No bevels.

## Motion

- Idle: the whole scene drifts between `rotateZ(-36deg)` and `rotateZ(-31deg)` with a 2° change in pitch over 16 s, ease-in-out, alternating. Barely visible; it keeps the model alive.
- Tree crown sways 3 px over 6 s, alternating.
- Floating stats around the model bob 8 px over 7 s, each with a different phase.
- Unit resize: 0.5 s ease on width, depth and position; 0.3 s colour change to clay-red and back.
- Page load: the headline, lede and input bar rise in with a stagger; the model is present from the first frame (no build-up animation), so the page never looks empty.
- Everything motion-related stops under `prefers-reduced-motion`.

## Interaction and data

- `window.aduScene.update({ lot_sqft, unit_sqft, over })` resizes the unit and sets the over state. The quick lot check calls it on every keystroke (debounced 250 ms).
- Pointer move over the stage tilts the model; pointer leave resets.
- The four floating stats are plain text with a silver-violet gradient fill and a drop shadow — not cards.

## If rebuilding in WebGL (Three.js / R3F)

- Orthographic-ish `PerspectiveCamera(30)` at roughly `(−4.5, 5.2, 6.5)` looking at the slab centre, matching the CSS angles above.
- `MeshStandardMaterial` with roughness 0.9, metalness 0; `DirectionalLight` key at intensity 1.6 with soft shadows (PCF, 2048 map, radius 4), `HemisphereLight` fill at 0.5 (sky `#e8eef2`, ground `#d9b08c` at low intensity), `AmbientLight` 0.25.
- Contact shadows: `ContactShadows` from drei under the slab, opacity 0.35, blur 2.5.
- Tree: `SphereGeometry` with a subtle vertex-noise displacement, or a low-poly icosphere; keep it stylised, not photoreal.
- Post: a touch of `SMAA`, no bloom, no vignette. Tone-map `ACESFilmic` at exposure 1.05.
- Keep to under 100 draw calls and no textures above 512 px; the page must stay light.

## If prompting an image or video model

"Architectural model photograph, studio lighting, soft morning key light from the upper left, matte paper-white house and small garage, a single backyard cottage in muted teal (or steel blue), one round green tree, on a sand-coloured drafting board with a faint grid and a thin dashed setback line, square edges, no bevels, slight three-quarter overhead view with mild perspective, long soft diagonal shadows, warm beige background with gentle tinted light, Scandinavian minimal, no people, no text." For video, add: "very slow drift of the camera, tree crown swaying gently, nothing else moves; 16 seconds, seamless loop."

## What not to do

- No rounded corners, bevels, glossy plastic, neon, or strong colour on anything but the unit.
- No people, cars, furniture, fences or landscaping beyond the one tree.
- No camera fly-ins, spins or build-up animations.
- Don't let the model exceed the stage; on phones it scales, it does not crop.
