# Contracts, picks and team data live in a separate private repo

This repo is public, but our sources' terms don't clearly let us publish contracts, draft picks, hard caps and exceptions.
So on 2026-12-29 we decided to keep that data in a second, private GitHub repo. It is the master copy, and it gives every
change a history. This repo keeps the code and the rules list.

## Considered options

- The project's shared folder: nothing to set up, but no history, and a website couldn't read it.
- A database from the start: faster with many visitors, but it needs hosting and extra work to keep a history. If the site
  needs the speed, we load the private repo into a database, and the repo stays the master copy.

## Consequences

- GitHub's checks on this repo can't see real data, so they use made-up teams. Checks on real moves run where the private
  repo is available.
- Data can move here once a source's terms clearly allow it.
