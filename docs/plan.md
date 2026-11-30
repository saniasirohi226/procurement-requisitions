# Plan

Answer each of these, in your own words.

- How did you break the work into sessions?
- What order did you build in, and why that order?
- What did you estimate versus what it actually took?
- What did you cut when you ran short?
## Build order and why
Core rules first (lifecycle, permissions, history), since everything else reads their data. Dashboard and alerts last because they only read data.
Deployment done in S1 so deployment problems appear early.

## Session 1:(setup, deployment, design (schema + decisions))estimated 2h, actual 4h 40min
Done: repo, FastAPI skeleton, Neon database, Render deployment,/health checks the database schema draft, first decisions.
Cut/changed: nothing yet.

## Day 2(30th November): estimated 5h, actual 10h
Done: requisition and line endpoints, audit events, tests, React list, form and
detail screens.
Went slower than planned: deployment setup (Render) and test speed (the suite
took over 20 minutes against a remote database).
Changed: Rejected status removed; rollback test rewritten.
Day 3: lifecycle rules, approval limits, receiving, overdue, approver
assignment, history timeline.