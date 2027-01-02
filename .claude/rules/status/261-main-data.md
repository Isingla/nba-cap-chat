# Real moves for the main data, with one yes (#261)
Updated: 2027-01-01

- Done: `python3 main_data.py` in the private repo offers everything the practice copy has that the main data doesn't, as one pull request in plain words.
  `python3 main_data.py yes COMMIT` saves it after Ishaan's yes, if the checks pass. Never the merge button, because GitHub can't stop a failing check there. Rules: `docs/DATA-FORMAT.md`, "Real moves for the main data".
- The data's date goes forward on a day without moves too. That needs a yes as well, because nothing reaches the main data without one.
- A move that a person changed by hand stays, and the difference is shown once. The Davis trade and the two Wizards waivers of December 31 were put in by hand.
- The daily update and the separate check are unchanged. It stops by itself once `saves_to` in `daily.json` isn't `practice` (#60).
- If a real move breaks one of the private repo's check scripts, nothing is offered and the message names the check.
- Next: it runs every morning after the daily update, or after the trial's own script (#59).
- Out of date in STATUS.md: nothing.
