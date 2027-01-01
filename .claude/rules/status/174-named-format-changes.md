# Named data format changes (#174)
Updated: 2026-12-31

- Done: the format number stays 21. Each change after it has a name, its own file in `format-changes/`, and a `format-NAME.txt` in the data. None so far.
  How to make one is in `docs/DATA-FORMAT.md`, "Changing the format", and why is in `docs/adr/0003`.
- Done: tickets that change the format don't wait for each other any more. Data without a change still loads, answers that need it say it isn't known, and
  no verdict is more than "likely" until the data has it, unless the change says why no verdict depends on it.
  Data with a change the code doesn't know is refused by name. A check that needs a missing change says WAITING FOR THE DATA.
- Two changes to the same csv file still conflict in that file. The private repo's README says how to build it again.
- Next: nothing. The names can be folded into a new number once there are many.
- Out of date in STATUS.md: nothing. "Format 21" there is still right, and there won't be a 22.
