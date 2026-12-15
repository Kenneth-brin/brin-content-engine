# Prompt: Brin Front Desk motion graphics reel in Higgsfield

**What this is for:** making the moving pictures of a Brin Front Desk reel in Higgsfield: clean, calm motion graphics in the brand's look (cream ground, soft brand gradient, floating phone and calendar cards), 9:16, about 20 to 30 seconds.

**The one rule that shapes everything:** AI video cannot be trusted with words. It misspells and invents text, and a reel that shows the product saying something it never says breaks our brand rules. So Higgsfield makes the **plates with no text** (motion, shapes, cards, light), and every word goes on top afterwards: in HyperFrames (the engine's reels) or any editor, using the exact copy and the product's exact sentences from `engine/content/lines.py`. Every shot prompt below says "no text" for that reason. Leave it in.

**Model and settings (checked against the workspace on 2026-12-15):**

| Setting | Value | Why |
|---|---|---|
| Model | Seedance 2.5 (Higgsfield's default video model) | 9:16, 4 to 30 s, reference images, shot to shot continuity |
| Mode | `omni_reference` with style references, or `t2v` with no images | References keep the look on brand |
| Aspect ratio | 9:16 | Reels, Stories, TikTok |
| Duration | 5 s a shot (one clip per shot); or one 25 s clip with all shots in one prompt | Separate shots are easier to redo one at a time |
| Resolution | 480p draft first, then finalize the keeper at 1080p | Drafts are cheap; finalize only what you keep |
| Audio | `generate_audio` off | The reel's music and accents are added afterwards |

**Reference images (optional, recommended):** 2 or 3 frames from a reel already made, as `image_references` (never `start_image` unless the shot must open on that exact frame), so the colours and calm stay on brand. A ready set with every word and the logo removed: `Downloads/brin-higgsfield-references/` on Kenneth's laptop, one frame per shot below (`01-hook-incoming-call.png` to `06-end-card-plate.png`, with a README). Frames with text also work as **style** references; the prompt still asks for no text.

---

## PROMPT START

### 1. Style block (paste at the top of every shot prompt)

```
Clean, calm 2D/2.5D motion graphics for a premium small-business software brand. Vertical 9:16.
Background: warm cream (#faf7f1), soft paper-like, with gentle out-of-focus gradient light in mint (#17ead9)
fading into periwinkle blue (#6078ea), low opacity, slowly drifting.
Objects: rounded white cards (#fffdf8) with thin warm-grey borders (#e6dfd3) and soft long shadows, floating
slightly above the ground; dark warm ink (#1e1810) for solid shapes; a thin mint-to-periwinkle gradient bar as
the only accent. Flat, minimal, editorial, like a high-end product launch film. Plenty of breathing room, but the
frame never feels empty.
Motion: smooth and confident, eased in and out, one clear move per shot (a slow push-in, a card gliding in, a soft
pulse). No shaking, no glitch, no fast flashing, no particles.
Leave the top third of the frame calm and uncluttered for a headline that is added later.
Absolutely no text, letters, numbers, logos, watermarks, UI labels or readable symbols anywhere.
```

### 2. Negative prompt (paste into the negative field if the model offers one, or end each prompt with it)

```
text, letters, words, numbers, captions, subtitles, logo, watermark, brand names, gibberish writing, robot,
android, AI brain, circuit board, glowing hologram, sci-fi HUD, neon, dark cyberpunk, people's faces, hands with
extra fingers, medical procedures, needles, syringes, before and after, money, dollar signs, charts going up,
clutter, busy background, camera shake, flicker, strobe
```

### 3. Shot prompts: "You close for the holidays. Your callers don't."

Each shot is the style block + the shot below. The words in brackets are what goes on top **afterwards**, so you can see what the plate must leave room for. Never put them in the prompt.

**Shot 1, the hook (5 s)**
```
A quiet, closed front desk at night rendered as minimal flat shapes: a simple reception counter silhouette in
dark warm ink, a small potted plant, a soft holiday garland of tiny warm lights draped along the counter edge.
The room is still. Then a smartphone shape resting on the counter softly lights up and gently vibrates, a calm
pulsing ring of mint light spreading from it. Slow push-in toward the phone. Top third stays empty cream.
```
[Overlay: "You close for the holidays. Your callers don't."]

**Shot 2, the call is answered (5 s)**
```
Close up on a large rounded white phone card filling the middle of the frame. Two empty speech-bubble shapes
slide in one after the other: a dark ink bubble from the right, then a light cream bubble from the left, each
landing with a soft spring. The bubbles are blank, no text. A thin mint-to-periwinkle bar glows at the top of
the card. Slow push-in.
```
[Overlay, in the bubbles: the caller's question, then the line's offer, exact product sentence]

**Shot 3, the time is held (5 s)**
```
The same white phone card. A third blank bubble arrives from the left and a small soft mint check-shape ring
pulses once around it, calm and reassuring. The card then glides gently upward and out of frame, leaving soft
gradient light on the cream ground.
```
[Overlay: "That's held for you and sent to the team to confirm."]

**Shot 4, the owner approves (5 s)**
```
A wide rounded white request card floats into the centre of the frame with a soft shadow, a periwinkle outline
and a rounded periwinkle button shape near its bottom left, all blank. A gentle push-in toward the button. A soft
fingertip-sized ripple of mint light presses the button; the button shape morphs smoothly into a small green
circle with a check mark drawn as a single stroke. Calm, satisfying.
```
[Overlay: card text and "Approved and on your calendar."]

**Shot 5, end card plate (5 s)**
```
Warm cream background with two large, slow, soft gradient glows (mint top left, periwinkle bottom right) breathing
gently. A thin mint-to-periwinkle bar draws itself from left to right in the lower middle of the frame. Nothing
else. Very still, elegant, lots of calm space for a logo and a call to action added later.
```
[Overlay: Brin Front Desk lockup, "Try the live demo.", "brinfrontdesk.com/demo"]

**One-clip version (25 s, if you would rather generate it in one go):** paste the style block, then "Five shots, 5 seconds each, smooth cuts, same look throughout:" followed by shots 1 to 5 numbered, then the negative prompt.

### 4. Template for any other idea

```
[Style block]

Shot <n> (<4 to 6> s): <one place or object, drawn as minimal flat shapes> + <the one move that happens> +
<the camera move: slow push-in / gentle glide / still>. <Where the headline will sit: keep that area calm>.
No text anywhere.
```
Rules for writing new shots:
- One idea and one move per shot. If you need two moves, make two shots.
- Show the product's moments as blank shapes (a phone card, bubbles, a request card, a button, a calendar grid). The real screens and words go on top afterwards.
- No people's faces (AI faces read as real customers, and we use no testimonials). Hands only if needed, and check every finger.
- Never robots, brains, circuits or holograms: the product is a virtual assistant, and the brand never shows it as a machine.
- Nothing clinical: no needles, treatments, before and after.
- Calm wins. The brand is a trusted peer of a med spa owner, not a hype ad.

## PROMPT END

---

## Before anything is posted (checklist)

- [ ] Every plate has **no readable text** (pause and scrub through each one; AI hides letters in screens and signs)
- [ ] All words are added afterwards, and the product's sentences are copied from `engine/content/lines.py` word for word
- [ ] No robot or "AI" imagery, no faces, nothing clinical
- [ ] Colours read as the brand: cream ground, ink, mint to periwinkle accent
- [ ] Headline area left calm in every shot; nothing important under the platform's buttons (the bottom third and right edge)
- [ ] The finished reel goes through the same approval as every other post
