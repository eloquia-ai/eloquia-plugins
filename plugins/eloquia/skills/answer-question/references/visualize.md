# Showing the data

Draw the chart when it lets the person see the answer faster than reading it. `tally.py` returns `chart`: a type chosen from the shape of the counts, and the data to draw. Use that type unless the person asks for another. Never retype or recalculate the numbers.

| What the data shows | `type` | Draw |
| --- | --- | --- |
| A ranking of three or more categories | `bar` | Bars sorted from most to least. Horizontal if the names are long |
| A change over three or more weeks or months | `line` | One line for each category, three at most |
| A few categories across a few groups, such as reasons by rep | `grouped bar` | Bars side by side, groups in the given order |
| Many categories across many groups | `table` | A table with the cells shaded by size |
| One or two numbers | `none` | A sentence |
| Examples or quotes | not counted | The quotes. No chart |

## Rules

- **No pie or donut charts.** A session can be in several categories, so the parts do not add up to a whole.
- **Start bars at zero,** and put the number on or beside each bar.
- **The title is the finding:** "Most prospects already have a system", not "Reasons by count". If the result is close or the sample is small, the title says so.
- **Say what was counted** under the title: "16 cold calls, December 1 to 22. A call can count more than once."
- **Highlight one thing.** Use one strong color for `highlight` and a quiet one for the rest. If `highlight` is empty, there is no clear winner, so give all bars the same color.
- **Color never carries the meaning alone.** Label the lines and bars directly where you can. No red and green for good and bad.
- **Show the gaps.** Add "3 sessions not checked" under the chart if the counts leave any out. Name anything in `left_out`.
- **Percentages** only of checked sessions, and only when there are at least 20. Otherwise show counts.
- **People:** never rank named people. If the question compares them, such as reasons by rep, list them by name and show what each heard. Do not sort them by count or highlight one.

## How to draw it

1. Use a chart tool in the conversation. If you don't see one, search your tools for "chart" before you decide that there is none.
2. If it can't draw that type, make a simple inline visual by the rules above.
3. If neither is available, use a table with the same numbers.

**Colors.** In the conversation, keep the app's own chart style. On a page made to share, use Eloquia's colors on white: `#557CF3` for the highlight, `#B4C3C9` for the other bars and `#202621` for text. For two or three lines or groups, use `#557CF3`, `#6A8B97` and `#202621`, in that order. If the person's company has its own colors, use those.

Draw one chart for each question. Put it right after the finding and leave out the counts table, because the chart replaces it. Then offer one other view if it would add something, such as "Want this by month?". If the person wants to share or keep it, offer to make a page with the chart, the quotes and the links.

If the person asks for a chart that would mislead, such as a pie of overlapping categories, say why in one sentence and offer the nearest one that works.
