# Billhopper

A nonpartisan tracker for the U.S. Congress. It is a plain website (`site/`) that reads JSON files, plus a script that refreshes those files from public sources each day. There is no server or database to run.

## Put it online

You need a free GitHub account. The repository must be public for free hosting.

1. Create a repository, for example `billhopper`, and put everything from this folder in it, including the hidden `.github` folder.
2. Get a free key at https://api.congress.gov/sign-up/. It arrives by email.
3. In the repository: Settings, Secrets and variables, Actions, New repository secret. Name it `CONGRESS_API_KEY` and paste the key.
4. Settings, Pages, Source: choose "GitHub Actions".
5. Actions tab, "Refresh data and publish", Run workflow.

The address is `https://<your username>.github.io/<repository>/`. The current data goes live within a few minutes. The first full refresh, which loads every bill, can take an hour or more and replaces it when done. After that it runs once a day. To use your own domain, add it under Settings, Pages.

## Add bills and notes

Nothing on the public site links to the admin page. Bookmark its address: your site's address followed by `#admin`.

The first time on each computer, paste a GitHub key that can change only this repository (the page explains how to make one) and choose a password. After that you need only the password. It is not stored anywhere: it encrypts the key in your own browser, so nobody can sign in from another computer without both. Someone who guesses the address sees only the sign-in page, and cannot save anything.

- "Fill in from the official record" copies what Congress.gov already knows, so you only write the plain-English parts.
- Your text is kept in `site/data/editor.json`, apart from the official records, so the refresh never erases it. When Congress.gov has a newer action or an official roll call, the public page shows that instead of what you typed.
- Drafts are kept in `drafts.json` and never appear on the site. Because the repository is public, someone who goes looking on GitHub could still read them.
- Every save is a commit, so you can undo any change from the repository's history.

## Visitor accounts (optional)

Without this the site works as before and saves lists in each visitor's browser. To let people sign up:

1. Create a new project at https://supabase.com. Keep it apart from any other site's project.
2. SQL Editor: paste `supabase-setup.sql` and run it.
3. Authentication, URL Configuration: set Site URL to your site's address and add the same address under Redirect URLs.
4. Authentication, Emails, SMTP Settings: connect an email service. Supabase's own mailer only writes to your project's team, so the public cannot confirm an account without this.
5. Authentication, Providers, Email: keep "Confirm email" on and set the minimum password length to 10.
6. Put the project's URL and its publishable (or anon) key in `site/data/accounts.json`. That key is meant to be public. Never put the secret or service_role key there.

Free Supabase projects pause after a week with little use, and accounts stop working until you resume the project.

## What happens in a new Congress

On the first run from January 4 of an odd year, the old Congress moves to `site/data/archive/` and a menu appears in the header for switching between them. The archive keeps updating until April, because the last bills can still be signed in January. Bill and vote numbers restart, and nothing in the new Congress overwrites the old one.

## Run it on your computer

    cd site && python3 -m http.server 8000

Then open http://localhost:8000. Opening `index.html` by double-clicking does not work, because browsers block it from reading the data files.

## Spending bills

The board finds each year's twelve bills by title and fills in committee reports, floor votes, packages, signing dates and the stopgap deadline. A new fiscal year appears by itself once its first bill is reported.

Congress.gov does not publish vote counts for appropriations markups, so those cells say "Done" or "Reported". To show the counts, add them to `site/data/approps-votes.json` (`sv` and `sd` for the subcommittee vote and date, `cv` and `cd` for the full committee, `n` for the House bill number). The FY2027 counts are already there, from https://www.congress.gov/crs-appropriations-status-table

## Recorded votes

Every House roll call comes from clerk.house.gov and every Senate vote from senate.gov, with each member's position. `positions.json` holds one letter per member per vote, in the order of `voters.json`: Y yes, N no, P present, X did not vote, O named a candidate for Speaker, - not serving. Bills passed by voice vote or unanimous consent have no such record.

## Finding members by ZIP code

`site/data/zips.json` maps Census ZIP code areas to House districts of the 119th Congress (from the public us-zipcodes-congress project). Ten states drew new maps for the 120th: Alabama, California, Florida, Louisiana, Missouri, North Carolina, Ohio, Tennessee, Texas and Utah. From January the site shows people there their senators and sends them to house.gov for the House district. When a ZIP table for the 120th is available, replace `zips.json` and set `after` to 120 in the `REDRAWN` line of `site/app.js`.

## Know its limits

- A bill's stage is read from its latest action line, and issues are matched from title words and committees. Neither is an official status.
- Spending bills are recognized by the wording of their titles. If Congress words one in a new way, it could be missed, so check the board against the CRS table when a big package moves.
- There is no staff directory. Congress does not publish one as open data; commercial directories license theirs.
- Followed members and tracked bills are saved in each visitor's browser, unless they sign in to an account. There are no email alerts.

## Change the name

Search for "Billhopper" in `site/index.html`. Colors, corner radius and type are at the top of `site/styles.css`, each with a light and a dark value.

## Phone alerts (optional)

Alerts tell people when a bill they track moves or a member they follow votes. They need visitor accounts, above.

1. On the admin page, open "Set up phone alerts" and make the keys. Follow the two steps it shows.
2. In Supabase, open Project Settings, API Keys, and copy a **secret** key. In GitHub, add it as an Actions secret named `SUPABASE_SECRET_KEY`. Never put it in any file.
3. Run the workflow once by hand, then turn on alerts from your own phone at `#alerts`.

`scripts/alerts.py` sends them after each full refresh, three times a day. It reads which bills and members people follow, never their notes. On iPhone and iPad, people must add the site to their Home Screen first; the page shows them how.

## Glossary

Terms are in `site/data/glossary.json`. Add, change or remove a line there and both the Glossary tab and the underlined words follow.

## This week

`scripts/week.py` rebuilds `site/data/week.json` seven times a day, three of them with the full refresh. It reads the House Majority Leader's bill list, the House Clerk's floor log, the Senate floor schedule and yearly calendar, the Senate Daily Press Gallery, the Senate hearing list, and Congress.gov for House committees. If a source is down, the page keeps the last version and names the source it could not reach. To run it by hand: `python scripts/refresh.py --week`.

## Failed, vetoed and overridden bills

Most bills show the usual five steps. A bill that failed a vote, was blocked in the Senate, or was vetoed shows the steps it really went through, with the vote. `outcomes()` in `scripts/transform.py` works this out from the recorded votes, the action lines, and the Senate's official veto list. That list has one page per President, so after a change of President update its address in `scripts/refresh.py`. If the automatic reading is wrong, pick the right stage in the admin form.

## Issue areas

Bills and votes are sorted into 20 areas by title words, committee and the Library of Congress's own subject for each bill, which the refresh reads. The rules are at the top of `scripts/transform.py`. To correct one bill, pick its topics in the admin form; your choice wins.

## Starting updates on time

GitHub's own schedule can start hours late. `supabase-timer.sql` makes the Supabase project start the updates instead, at 8:09 a.m., 3:09 p.m. and 8:09 p.m. Eastern.

1. Make a fine-grained GitHub key for this repository only, with **Actions: Read and write**.
2. In Supabase, save it in Vault under the name `github_timer`.
3. Run `supabase-timer.sql` in the SQL Editor.

When the key expires, make a new one and replace the value in Vault. GitHub's schedule fills in until then.
