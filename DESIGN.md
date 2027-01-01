---
name: NBA cap chat
description: A calm, near-black answer page where the verdict comes first and the numbers line up
colors:
  court-black: "#000000"
  panel: "#0f0f10"
  bar-track: "#17171a"
  chalk: "#ededee"
  chalk-soft: "#c9c9cf"
  note-gray: "#a1a1a1"
  quiet-gray: "#8b8b93"
  hairline: "#262626"
  line-strong: "#55555b"
  gain-green: "#25cb64"
  loss-red: "#ff3b3f"
  cap-line: "#ededee"
  tax-line: "#ffd21f"
  first-apron-line: "#ff8a1a"
  second-apron-line: "#ff3b3f"
typography:
  verdict:
    fontFamily: "Geist, sans-serif"
    fontSize: "32px"
    fontWeight: 400
    lineHeight: 1.1
    letterSpacing: "-0.035em"
  headline:
    fontFamily: "Geist, sans-serif"
    fontSize: "20px"
    fontWeight: 500
    lineHeight: 1.4
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Geist, sans-serif"
    fontSize: "18px"
    fontWeight: 500
    lineHeight: "24px"
    letterSpacing: "-0.015em"
  body:
    fontFamily: "Geist, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: "20px"
  row:
    fontFamily: "Geist, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: "18px"
  note:
    fontFamily: "Geist, sans-serif"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: "16px"
  number:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontSize: "1em"
    fontWeight: 400
    letterSpacing: "-0.055em"
rounded:
  tag: "6px"
  field: "22px"
  ask-box: "30px"
  pill: "99px"
spacing:
  row: "8px"
  gutter-phone: "20px"
  section: "22px"
  tap: "44px"
components:
  ask-box:
    backgroundColor: "{colors.court-black}"
    textColor: "{colors.chalk}"
    rounded: "{rounded.ask-box}"
    padding: "6px 8px 6px 22px"
  pick-card:
    backgroundColor: "{colors.court-black}"
    textColor: "{colors.chalk}"
    typography: "{typography.note}"
    rounded: "{rounded.tag}"
    padding: "4px 8px"
  search-field:
    backgroundColor: "{colors.court-black}"
    textColor: "{colors.chalk}"
    rounded: "{rounded.field}"
    height: "44px"
    padding: "0 14px"
---

# Design System: NBA cap chat

Agreed 2026-12-31 on a mockup with made-up teams and players, checked in Chrome only. Sizes are for computers. Phone sizes
are given where they differ. What the site says is in docs/PRODUCT.md. This file is only how it looks.

## Overview

**Creative North Star: "The Quiet Arena"**

A dark court before tip-off. One question, one answer, and lots of empty space around both. A front office analyst could
use it and a casual fan can read it.

The verdict comes first, then one picture, then short rows. Everything else is a tap away in Details. If a screen needs a
sentence to explain itself, the screen is wrong.

**Key Characteristics:**
- Pure black, thin lines, no boxes around content.
- Two colors carry meaning: green for a gain, red for a loss or a broken rule.
- Each team has its own color, and it only ever means that team.
- Numbers are in one number font and line up.
- The ball is the one showpiece. Everything else stays quiet.

## Colors

Black and gray, with color only where it says something.

### Neutral
- **Court Black** (#000000): every page background.
- **Panel** (#0f0f10): the saved chats drawer. Nothing else.
- **Chalk** (#ededee): verdicts, names, numbers, the chosen tab.
- **Soft Chalk** (#c9c9cf): secondary text people still have to read.
- **Note Gray** (#a1a1a1): labels, dates, ranges. Never darker for text that matters.
- **Quiet Gray** (#8b8b93): the question, labels, row names.
- **Line Strong** (#55555b): outlines and marks that have to be seen. Never text.
- **Hairline** (#262626): lines between rows.
- **Bar Track** (#17171a): the empty part of a bar.

These nine are the only grays. A new one needs a reason.

### Meaning
- **Gain Green** (#25cb64): legal, a gain, underpaid.
- **Loss Red** (#ff3b3f): not legal, a loss, overpaid, over a line.

### Payroll lines
- **Cap** (#ededee), **Tax** (#ffd21f), **1st apron** (#ff8a1a), **2nd apron** (#ff3b3f). The same color for the same line
  when a chart shows several, always with its name. Where the names only fit in a
  key below, the 2nd apron is drawn thicker. A chart with only one line draws it white.

### Named Rules
**The Never Color Alone Rule.** Green and red always come with a plus or minus sign, a word, or a direction.

**The Team Color Rule.** A team's color marks its dot, its bars and its part of the ball. It never means good or bad, and it
never colors text.

**The Full Strength Rule.** Good, bad and the payroll lines use strong, plain colors, never pastel (decided 2026-12-31). Red reads
as bad and yellow, orange, red read as getting worse, so we keep them even though a few teams use nearly the same: the Trail
Blazers' first color, and second colors such as the Thunder's red and the Knicks' orange. Our green and white stay clear of all 30.

**The Stand Apart Rule.** Because of those teams, a line or an over-the-line part never relies on color. A payroll line sticks
out above and below the bar, with a thin black gap on each side, over a darker part of the bar. The part over a line has the
same black gap. Check a new chart with the Trail Blazers, Thunder, Knicks and Heat before calling it done.

**The Two Teams Rule.** Every team shows its first color. If two teams in one answer look alike (under 0.12 apart in OKLab), one
of them shows its second color, whichever is clearest. Three or more teams that all clash may use a lighter or darker shade.
Code picks, nobody picks by eye. Of the 435 pairs, 173 need a second color, and none is too close after that.

Colors keep their own hue. Code only makes them light enough for black (at least 4 to 1). White becomes silver, because
white is ours. Black can't show on a black page, so teams whose first color is black use their next one.

### Team colors
First and second color, before code lightens them. Looked up 2026-12-31 on
[Wikipedia](https://en.wikipedia.org/wiki/Module:Sports_color/basketball) and [1000logos](https://1000logos.net/nba-team-colors/).
They agree closely, but a few shades differ a little. Check each team's own brand page before launch.

| Team | First | Second | Team | First | Second |
|---|---|---|---|---|---|
| ATL | #C8102E | #FFC72C | MIA | #98002E | #F9A01B |
| BOS | #007A33 | #BA9653 | MIL | #00471B | #EEE1C6 |
| BKN | #FFFFFF | #707372 | MIN | #1D428A | #009A44 |
| CHA | #00788C | #1D1160 | NOP | #0C2340 | #B9975B |
| CHI | #CE1141 | #FFFFFF | NYK | #1D428A | #F58426 |
| CLE | #860038 | #B9975B | OKC | #007AC1 | #EF3B24 |
| DAL | #00538C | #BBC4CA | ORL | #0050B5 | #C4CED4 |
| DEN | #0E2240 | #FEC524 | PHI | #1D428A | #C8102E |
| DET | #1D428A | #C8102E | PHX | #1D1160 | #E56020 |
| GSW | #1D428A | #FFC72C | POR | #E03A3E | #FFFFFF |
| HOU | #C8102E | #FFCD00 | SAC | #5A2D81 | #707372 |
| IND | #0C2340 | #FFCD00 | SAS | #C4CED4 | #FFFFFF |
| LAC | #0C2340 | #C8102E | TOR | #CE1141 | #FFFFFF |
| LAL | #552583 | #FDB927 | UTA | #330072 | #7BA4DB |
| MEM | #5D76A9 | #F5B112 | WAS | #002B5C | #E31837 |

## Typography

**Text:** Geist. **Numbers:** Geist Mono for every dollar amount, also inside a sentence. Two exceptions stay in Geist: a
question someone typed, and a button.

### Hierarchy
- **Verdict** (400, 32px; long ones 24 or 28px; phone 15 or 16px): inside the ball.
- **Headline** (500, 20px; phone 18px): the one line answer when there's no ball.
- **Title** (500, 18px; phone 15px): team names, who likely gets more.
- **Body** (400, 14px): player names and main rows.
- **Row** (400, 13px): labels, tabs, Details. Section headings are the same size at weight 500,
  near white, and centered only under a ball.
- **Note** (400, 12px): ranges, dates, small labels. Nothing people need is smaller than 12px.

**The Size Rule.** 12, 13, 14, 16, 18, 20, 24, 28 or 32px. Phones also use 15px for names. Only the opening screen goes bigger.

**The Decimals Rule.** Two decimals for a salary or limit in a trade or signing ($7.86M). One for payrolls and contracts
($202.1M). None for our own estimates ($49M). Limits and room always round down, so nobody is told they can spend money they
don't have.

**The Two Weights Rule.** Only 400 and 500. Size and gray do the rest.

## Layout

- One centered column. Reading and rows are 560px wide, the ask box 720px, a list of moves with three or more
  teams 820px, and the payroll chart of a trade 960px. Phones keep 20px at each side.
- Order of an answer: the question in gray, the ball or headline, the date of the data, who gets what, wins, payroll, Details.
- The team with the lower payroll after the trade goes on the left.
- A player answer goes: pay against play, wins, contract, then rows. If the question was about his contract, that comes first.
- The ask box sits at the bottom once there's an answer, and answers stack above it.
- The main break between phone and computer is 900px. Narrow phones (320px) must work too.
- Every tap target is 44px tall, even when it looks smaller.

## Elevation & Depth

No shadows on content and no stacked panels. Depth comes from two places only: the see-through ball, and the soft glow
behind the chosen team.

## Shapes

Straight thin bars with square ends (12px tall for one team's payroll, 8px for every other
bar, 4px for next season). Circles for dots and the ball. Rounded corners only
on things people press or type in.

## Components

### Logo
A basketball that is also a speech bubble, then "AskGM" in Geist Medium. Ishaan picked it on 2026-12-31 from ten.
The files are in `brand/`:
- `logo.svg`: the ball and the name, for large sizes.
- `logo-small.svg`: the same with thicker ball lines, for the page header and share cards.
- `icon.svg`: the ball alone, for 33px and up.
- `icon-small.svg`: the ball alone with thicker lines, for 32px and under. Phones use it in the header.
- `browser-tab.svg`: only for the browser tab. It follows the visitor's light or dark setting, so it can vanish on our
  black page.

Rules:
- Put the first four straight into the page and set `color`. Loaded as an image they turn black. If the same file is on a
  page twice, give each copy its own mask id, or the ball can lose its lines.
- One color: #ededee on black, which includes the strip on share cards. #171717 is only for the logo on white. No team
  color, green or red. The ball's lines are cut out, so what's behind shows through.
- All four ball lines show at every size. Never drop one to save room.
- In the page header the logo is 24px tall and in the middle. Phones show the ball alone once there's an answer.
- It moves once when the page opens, in under a second: the ball pops in from its tail (0.45s), then its lines draw
  (0.5s, starting at 0.18s, a little longer than other arrivals), with the arriving curve. The name doesn't move. After
  that it stays still.
- Don't tilt, stretch or outline it, and don't put it in a box.
- Never write "GM" alone as a logo, because it's General Motors' name. No NBA or team marks.

### The ball
The verdict sits inside a see-through ball drawn in thin lines. Each team colors its share and a white seam joins them.
- **Legal:** whole, thin green line under the word.
- **Not legal:** the halves are pulled apart with red edges, thin red line under the word.
- **Likely:** dotted seam and dashed underline. **We say:** double seam and double underline. **Can't tell:** a gray ball.
- One team colors the whole ball. Cap rules and league questions have no ball.

### Charts
- **Payroll bar:** white and team color for players, gray stripes for dead money, plain gray for top-ups, and the closest
  line marked with how far over or under it the team is.
- **Likely range:** a bar that fades at both ends, strongest in the middle, with a white mark at our estimate.
- **Which pay chart:** the ladder of pay words when the question is about his pay and he's overpaid or underpaid, two
  bars everywhere else.
- **Pay against play:** white is pay, the team's color is play. The estimate is big and the range is small under it.
- **Long lists:** draw everyone as thin lines, let people drag a window, and list the names under it.

### Details
Closed by default. Rows, not sentences. Two teams put the label in the middle with a team on each side. On phones, three or
more teams put the label above their numbers.

Every "not legal" ends with the rule's name and a link to it. "We say" adds what's for it, what's against it and what would
settle it. Every answer about the league has "This looks wrong" at the bottom.

### Bonuses
A team whose bonuses count toward an apron always says so next to the number: "counts $2.0M in bonuses".

### Old data
The date turns white and says how old the data is, once it is three days old.

### Terms
A word a casual fan may not know gets a dotted underline. A tap opens a small card with the plain meaning and the rule.

### Pick and cash cards
Small separate cards with a thin border, 12px text, one line each. A blocked pick gets a red border.

### Share cards
Tall and wide. Two teams get a half each in their own color, with a line down the middle and the ball on it. Three or more
teams get a row each. Only the verdict, how sure it is, who gets what, wins, and one line. A less sure verdict
adds its reason under that line. The logo and the data's
date go on a black strip at the bottom, never on a team color, because the logo is hard to see on silver. Everything
else stays on the page.

### Tabs and buttons
Tabs are plain text, with a thin white line under the chosen one. No filled buttons.

### Motion
- Two curves only. Arriving: cubic-bezier(.23,1,.32,1), 0.35 to 0.45s. Moving from one place to another:
  cubic-bezier(.77,0,.175,1). Changes people make themselves are faster (0.12 to 0.2s).
- The ball starts drawing, then the verdict, then the rest. The verdict can be read before the payroll shows.
- Nothing moves under someone's finger, and nothing loops once an answer is on screen.
- With animations turned off, everything just appears.

## Do's and Don'ts

### Do:
- **Do** put the verdict first and say how sure it is.
- **Do** use the same chart for the same thing on every screen.
- **Do** show the date of the data on every answer.
- **Do** use plain words: "Trade credit", "Free agent money", "Playing like a star".
- **Do** check each new screen at 320, 393 and 1280px wide, with long names and the largest numbers.

### Don't:
- **Don't** add small text that explains the screen. Cut it or put it behind a tap.
- **Don't** use arrows. The one down chevron for "more below" is the exception.
- **Don't** put text inside bars.
- **Don't** use pastel colors, neon, big blocks of color or boxes around content. Share cards are the exception for color.
- **Don't** crowd a card. If two sides aren't clear at a glance, take something out.
- **Don't** use a gradient as decoration. It only shows a range or fades a share card's color.

### Kept on purpose
A review asked about these. They stay:
- A higher payroll is red even on a legal trade, because it costs the team room. The sign says which way it went.
- There's no text or names inside bars, even though that means reading a name above the bar.
- A trade that isn't legal shows no wins. The next step is fixing it.
- The verdict ball has no gradient or shine. It's lines only.
