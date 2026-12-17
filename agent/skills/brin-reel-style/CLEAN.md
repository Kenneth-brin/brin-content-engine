# Clean reels: the rules that prevent glitches

Every rule here comes from a glitch that really happened while building the kit, the pattern reel and the first agent
reels. Follow them while you build; then look for each one in your frames before you hand back.

## Frame 0 and starting states

1. **Hide in CSS.** Anything that appears later starts hidden in the stylesheet (`opacity: 0`), never with
   `tl.set(..., 0)`: a set at 0 does not render while the playhead sits on 0, so frame 0 shows it.
2. **A late `fromTo` whose start state is visible needs `immediateRender: false`.** A `fromTo` writes its start state
   the moment it is created. A panel tweened `{ yPercent: 100, opacity: 1 } → { yPercent: 0 }` at 17 s sat visible
   below the frame from frame 0 and leaked a glow into three scenes. Rule: if the start state makes it visible, or it
   is not the first tween on that property, add `immediateRender: false`.
3. **The hook is on screen at frame 0.** Line 1 of the first headline is visible at 0 (no entrance); line 2 may land
   in the first 0.5 s.

## Motion

4. **Transforms only.** Animate `x`, `y`, `scale`, `rotation`, `opacity`, `filter`, `clipPath`, colours,
   `backgroundSize`. Never `left`, `top`, `width`, `height` (they snap to whole pixels and stutter; the check fails it).
   To "grow into a card", scale the frame out and open the card from scale 0.4.
5. **Time only.** No `tl.add(fn)`, no `setTimeout`, no `Math.random`, no `Date`. A "random" rhythm is a formula
   (`24 + ((i * 37 + step * 13) % 60)`).
6. **Plain selectors.** No template literals; build selectors with `+`.
7a. **Filters keep the same functions.** Every `filter` a tween writes names `blur()` and `brightness()`, in that
   order (`"blur(0px) brightness(1)"`, never `"blur(0px)"` alone), and cards start with
   `filter: blur(0px) brightness(1)` in the stylesheet. A tween from `blur(0px)` to `blur(2px) brightness(0.9)`
   starts brightness at 0: the card flashes black (round 2, 17 Dec 2026). Code refuses a page that mixes them.
7. **One thing moves at a time where the eye is.** A card may not travel through a headline that is still on screen:
   take the headline out first.

## Layout

8. **The safe column, centred.** Reading text in x 180 to 900 (centre x 540, the frame's middle), y 288 to 1248, never
   past x 120 or 960. Cards are 720 wide at x 180 and their text keeps `padding-right: 30px` or more. Anything centred
   is centred on x 540.
9. **Headlines never take three lines.** Line 1 (76 px) at most about 20 characters, line 2 (96 px italic) at most
   about 17. Longer: shorten the words (best) or step the size down to 84 / 64 px, never wrap.
10. **Sentences wrap; labels don't.** `white-space: nowrap` only on labels of four words or fewer. A product sentence
    always wraps inside its card. A state that swaps in place (Waiting for you → Approved and on your calendar) puts
    both versions in the same box, the second absolutely positioned with `left` and `right` set.
11. **Mark intended overlap and decoration.** A pile or scatter sits in a `data-layout-allow-overlap` container.
    Glows, rings, waves, the focus frame and taps carry `data-layout-ignore`; a ground with glows past the frame
    carries `data-layout-allow-overflow`.
12. **28 px floor** for anything read. Small labels are 28 px mono, not 20.

## Timing

13. **Reading time:** each headline and product sentence holds 0.5 s + 0.3 s a word once settled. A product sentence
    of 15 words or more gets a beat of its own (about 5 to 7 s with the card around it).
14. **The last line holds 2 s** after it lands, before the film ends.
15. **Beat locks are hints.** Lock 1 to 3 big moments (the turn, the press) to strong cues; never shorten a reading
    hold to hit a beat.

## Truth on screen

16. **A calendar is consistent.** Times offered are inside the free block shown (never on a busy block or the owner's
    own appointment); a date is a real weekday in the coming weeks; the slot a time flies into matches it.
17. **Say what the product says.** "Held until you decide" (the product's words), not "held until you're back" or
    any promise of how long. Approved answers appear as the owner's card, never as the line's reply.
18. **Colours from the brand palette only** (the kit's `:root` plus the brand's own: `#4356c9`, `#6078ea`, `#17ead9`,
    `#faf7f1`, `#0a1220`, `#f4f1ea`, `#177087`), tints as `rgba()` of them. No new hex values; code refuses them.

## Check, look, fix (before you hand back)

19. `npx --yes hyperframes@0.10.22 check`: 0 errors and no layout warnings. Contrast and craft warnings during a fade
    are fine; on a settled frame they are not.
20. `npx --yes hyperframes@0.10.22 snapshot --review`: look at every scene sheet and every seam strip. Hunt for: a
    leak at frame 0 or a ghost of something that should be hidden; clipped or overflowing text; a headline on three
    lines; a card crossing text; an empty or dead frame longer than a second; anything off the column or not centred
    on x 540; any filler (placeholder bars, decorative symbols, rings, faded cards that say nothing): delete it.
21. Then `snapshot --at` each headline's settled moment and the last frame. Fix, check again, look again.
22. Read your captions against the rules once more (a scroll-stopping first line from the reel's story; at most one
    quote, word for word; the link; the music credit), and look again for any name next to a caller or client.
