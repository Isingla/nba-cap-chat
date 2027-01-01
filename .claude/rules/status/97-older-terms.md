# Comparing new protection with older terms on the same pick (#97)
Updated: 2027-01-01

- Done: a pick lands in one place, and older terms and new protection are both judged by it (rule P1). A team that owes its first at 6-30
  can now send it top-5 protected without breaking the Stepien rule. Fallback picks and trades in a row use the same place.
- Done: a pick that can never arrive, or a swap that can never happen, is named, with the reason. It's "can't tell" if
  a team can send one (P5), and it likely doesn't count as dealing with another team (T19, three cap guides that may share one source).
- Done: `linked_firsts.csv` says where the picks land each way, by the named format change `pick-landings`. The biggest real group was
  checked by trying every draft order.
- Checked on the real teams: 1,506 protected firsts give what random drafts give, and 9 Nuggets trades what we worked out by hand.
- New "can't tell": protection on a second that's still open, because our data doesn't say where those land. Before, it was "legal" without looking.
- Also fixed: `checks/real_years.py` let players go "today", so it broke once the data was more than three days old. Now it uses the data's day.
- Next: #171, and #207 for the seconds.
- Out of date in STATUS.md: nothing.
