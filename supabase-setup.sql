-- Billhopper accounts. Paste all of this into the SQL Editor of a NEW Supabase project and press Run.
-- Each person can reach only their own rows; people who are not signed in can reach none.

create table public.saved_items (
  user_id    uuid        not null default auth.uid() references auth.users (id) on delete cascade,
  key        text        not null check (key ~ '^(seen|member-[A-Z0-9]{4,10}|[0-9]{3}-[A-Z]{1,7}-[0-9]{1,6})$'),
  data       jsonb       not null check (pg_column_size(data) < 20000),
  updated_at timestamptz not null default now(),
  primary key (user_id, key)
);

alter table public.saved_items enable row level security;

create policy "read own"   on public.saved_items for select to authenticated using ((select auth.uid()) = user_id);
create policy "add own"    on public.saved_items for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "change own" on public.saved_items for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "remove own" on public.saved_items for delete to authenticated using ((select auth.uid()) = user_id);

revoke all on public.saved_items from anon, authenticated;
grant select, insert, update, delete on public.saved_items to authenticated;

-- Keeps one account from filling the database, and stamps the time of each change.
create function public.saved_items_guard() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  if tg_op = 'INSERT' and (select count(*) from public.saved_items s where s.user_id = new.user_id) >= 3000 then
    raise exception 'This account has reached its limit of saved items.';
  end if;
  new.updated_at := now();
  return new;
end $$;
create trigger saved_items_guard before insert or update on public.saved_items for each row execute function public.saved_items_guard();
revoke all on function public.saved_items_guard() from public, anon, authenticated;

-- Lets a signed-in person erase their own account. Their saved items go with it.
create function public.delete_my_account() returns void language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then raise exception 'Sign in first.'; end if;
  delete from auth.users where id = auth.uid();
end $$;
revoke all on function public.delete_my_account() from public, anon;
grant execute on function public.delete_my_account() to authenticated;

-- Phones and computers that asked for alerts. Each person reaches only their own; the sender reads them with the secret key.
create table public.push_devices (
  user_id    uuid        not null default auth.uid() references auth.users (id) on delete cascade,
  endpoint   text        not null check (length(endpoint) < 1000 and endpoint ~ '^https://(fcm\.googleapis\.com|jmt17\.google\.com|[a-z0-9.-]+\.push\.services\.mozilla\.com|[a-z0-9.-]+\.push\.apple\.com|[a-z0-9.-]+\.notify\.windows\.com)/'),
  p256dh     text        not null check (length(p256dh) between 80 and 100),
  auth       text        not null check (length(auth) between 16 and 40),
  bills      boolean     not null default true,
  votes      text        not null default 'final' check (votes in ('final', 'all', 'off')),
  updated_at timestamptz not null default now(),
  primary key (user_id, endpoint)
);
alter table public.push_devices enable row level security;
create policy "read own"   on public.push_devices for select to authenticated using ((select auth.uid()) = user_id);
create policy "add own"    on public.push_devices for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "change own" on public.push_devices for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "remove own" on public.push_devices for delete to authenticated using ((select auth.uid()) = user_id);
revoke all on public.push_devices from anon, authenticated;
grant select, insert, update, delete on public.push_devices to authenticated;
grant select, delete on public.push_devices to service_role;
grant select on public.saved_items to service_role;

create function public.push_devices_guard() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  if tg_op = 'INSERT' and not exists (select 1 from public.push_devices d where d.user_id = new.user_id and d.endpoint = new.endpoint)
     and (select count(*) from public.push_devices d where d.user_id = new.user_id) >= 10 then
    raise exception 'Alerts are already on for ten devices.';
  end if;
  new.updated_at := now();
  return new;
end $$;
create trigger push_devices_guard before insert or update on public.push_devices for each row execute function public.push_devices_guard();
revoke all on function public.push_devices_guard() from public, anon, authenticated;
