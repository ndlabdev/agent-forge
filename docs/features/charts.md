# Charts

How the app draws its charts (nuxt-charts / vue-chrts over unovis), and the
rules every new chart follows. Written after fixing several charts that showed
data wrongly on 2026-10-26.

## What went wrong

| Symptom | Cause |
|---|---|
| A stacked bar's tooltip showed raw JSON: `{ "label": "Oct 15", "succeeded": 13, … }` | For stacked bars, unovis hands the tooltip a wrapper, `{ datum, index, stacked, … }`. vue-chrts' default tooltip titles it with the wrapper's first value (the row object), and finds no series in it. |
| Bars rose past the top gridline | A bar chart's value axis ends at the largest value (13), but its last tick is lower (10 or 12). vue-chrts' `BarChart` has no domain setting. |
| The day axis read 0, 5, 10… (or 0, 0.5, 1…) | `x-axis="date"` without an `x-formatter`: the axis shows the row index. |
| A date shifted a day in zones behind UTC | `formatShortDate("2026-10-25")` reads a date-only string as UTC midnight. |
| Admin growth: 30 days drawn as 4 points | The API returned only the days with sign-ups. |
| Daily totals drawn as smooth hills | An area chart with `MonotoneX` between days, for numbers that belong to one day each. |
| "0.5 users", "0.1 errors" | Count axes with fractional ticks. |

## The rules

- **Daily totals are bars:** `ChartDailyBars` (`components/chart/DailyBars.vue`).
  It is used for runs per day (Monitoring, through `RunOutcomeChart`), cost,
  tokens, and admin growth. It does the following for you:
  - the day on the x axis via `formatDay`, with as many labels as fit (`useDayTicks`);
  - a value axis ending on a round number with its gridline (`niceScale` in
    `utils/chart.ts`). Since the library has no domain setting, an invisible
    `_room` segment tops each day up to that number. Hovering over it still
    shows the day;
  - whole-number ticks for counts (`integer`, default `true`), and `format` for
    money or anything else;
  - its own tooltip (`ChartTooltip`): the day, then each series and its value;
  - its own legend when there is more than one series;
  - a description in words for screen readers (`role="img"` + `aria-label`).
- **Rates over time stay a line** (`AreaChart`), with:
  - `useDayAxis` for the day axis, the 0-to-round-number domain and whole ticks;
  - `CurveType.Linear` — no smoothing that suggests values between days;
  - a tooltip title that says when a day had no runs, so a 0% there doesn't
    read as "perfect".
- **The API sends every day of the period**, with 0 on quiet ones.
- **Bar charts with a stacked mode** (artifact charts, `ChartView`) render
  their tooltip through `ChartTooltip`, finding the row in the wrapper.
- **Colors:** bars need 3:1 against the card, so use green-600, red-600,
  amber-600, indigo-500 or violet-600, not their 400 shades.

## Verifying a chart

Read the axis texts and hover over the tallest bar in a real browser (see the
E2E scripts in `docs/DASHBOARD_PLAN.md`). The tooltip is filled when the
pointer arrives, before Vue has re-rendered. A script therefore has to move the
pointer a few pixels more than once; a person moving the mouse never notices.
