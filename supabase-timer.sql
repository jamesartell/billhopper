-- Billhopper's timer. It tells GitHub when to update the site, on Eastern time all year.
-- Run it once in Supabase's SQL Editor, after saving the GitHub key in Vault under the name github_timer.
-- Running it again is safe. To turn the timer off: select cron.unschedule('billhopper-timer');
create extension if not exists pg_cron;
create extension if not exists pg_net;
create schema if not exists private;

create or replace function private.start_update(week_only boolean default false) returns text
language plpgsql set search_path = '' as $$
declare k text;
begin
  select regexp_replace(decrypted_secret, '\s', '', 'g') into k from vault.decrypted_secrets where name = 'github_timer';
  if k is null then raise exception 'No secret named github_timer was found in Vault. Add it there first.'; end if;
  if k !~ '^(github_pat_|ghp_)' then raise exception 'The secret github_timer does not look like a GitHub key. It should start with github_pat_.'; end if;
  perform net.http_post(
    url := 'https://api.github.com/repos/jamesartell/billhopper/actions/workflows/refresh.yml/dispatches',
    headers := jsonb_build_object('Authorization', 'Bearer ' || k, 'Accept', 'application/vnd.github+json', 'Content-Type', 'application/json', 'User-Agent', 'billhopper-timer'),
    body := jsonb_build_object('ref', 'main', 'inputs', case when week_only then jsonb_build_object('week', 'true') else '{}'::jsonb end),
    timeout_milliseconds := 20000);
  return 'GitHub was asked to start an update.';
end $$;

-- Checks the clock every hour. Everything at 8 a.m., 3 p.m. and 8 p.m.; only the weekly schedule in between.
create or replace function private.timer(at timestamptz default now()) returns text
language plpgsql set search_path = '' as $$
declare h int := extract(hour from at at time zone 'America/New_York');
begin
  if h in (8, 15, 20) then return private.start_update(); end if;
  if h in (6, 11, 13, 17) then return private.start_update(true); end if;
  return 'Nothing to do this hour.';
end $$;

revoke all on schema private from public;
revoke all on all functions in schema private from public;

select cron.schedule('billhopper-timer', '9 * * * *', 'select private.timer()');

-- Starts one small update now, to prove that it works.
select private.start_update(true);
