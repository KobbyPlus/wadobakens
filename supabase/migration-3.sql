-- Wadobakens HQ: push notifications.
-- Phones register here; the updater (GitHub Actions) reads the queue through push_pull/push_done,
-- which only work for whoever holds the push key, then sends the notifications.

create table if not exists push_subs (
  id bigserial primary key,
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  endpoint text unique not null,
  p256dh text not null,
  auth text not null,
  topics text[] not null default '{ann,book,faab,trades,final}',
  created_at timestamptz default now()
);
alter table push_subs enable row level security;
drop policy if exists own on push_subs;
create policy own on push_subs for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
grant select, insert, update, delete on push_subs to authenticated;
grant usage on sequence push_subs_id_seq to authenticated;

create table if not exists push_queue (
  id bigserial primary key,
  topic text not null,
  title text not null,
  body text not null,
  url text not null default './',
  target text,                 -- a manager id, or null for everyone
  dedupe text unique,
  created_at timestamptz default now(),
  sent_at timestamptz
);
alter table push_queue enable row level security;
drop policy if exists test_self on push_queue;
create policy test_self on push_queue for insert to authenticated with check (topic = 'test' and target = my_manager());
grant insert on push_queue to authenticated;
grant usage on sequence push_queue_id_seq to authenticated;

create table if not exists push_state (key text primary key, value text);
alter table push_state enable row level security;

-- Queue a notification when the commissioner posts, publishes lines, or moves someone's FAAB.
create or replace function push_on_announcement() returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into push_queue(topic, title, body, url) values ('ann', '📣 Commissioner''s Desk', left(new.body, 180), './#league');
  return new;
end $$;
drop trigger if exists push_ann on announcements;
create trigger push_ann after insert on announcements for each row execute function push_on_announcement();

create or replace function push_on_line() returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into push_queue(topic, title, body, url, dedupe)
  values ('book', '🎰 Week ' || new.week || ' lines are up', 'The commissioner posted sportsbook lines. One bet a week, so pick carefully.', './#league',
          'book:' || new.season || ':' || new.week || ':' || to_char(now(), 'YYYYMMDDHH24'))
  on conflict (dedupe) do nothing;
  return new;
end $$;
drop trigger if exists push_line on lines;
create trigger push_line after insert on lines for each row execute function push_on_line();

create or replace function push_on_faab() returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into push_queue(topic, title, body, url, target)
  values ('faab', case when new.amount >= 0 then '💰 +$' || new.amount || ' FAAB' else '💸 -$' || abs(new.amount) || ' FAAB' end,
          new.reason, './#activity', new.manager_id);
  return new;
end $$;
drop trigger if exists push_faab on faab_ledger;
create trigger push_faab after insert on faab_ledger for each row execute function push_on_faab();

-- The updater's side. The key is checked against its SHA-256, so the key itself never lives here.
create or replace function push_key_ok(k text) returns boolean language sql immutable as $$
  select encode(sha256(convert_to(coalesce(k, ''), 'UTF8')), 'hex') = '7a55f0b428bceeffdde88ea25e67a4f86fbf6a084a111820ca34438a2356a4b3' $$;

create or replace function push_pull(k text) returns json language plpgsql security definer set search_path = public as $$
begin
  if not push_key_ok(k) then raise exception 'no'; end if;
  return json_build_object(
    'queue', coalesce((select json_agg(q order by q.id) from (select id, topic, title, body, url, target from push_queue where sent_at is null and created_at > now() - interval '1 day' order by id limit 50) q), '[]'),
    'subs', coalesce((select json_agg(json_build_object('endpoint', s.endpoint, 'p256dh', s.p256dh, 'auth', s.auth, 'topics', s.topics, 'm', p.manager_id))
                      from push_subs s left join profiles p on p.user_id = s.user_id), '[]'),
    'state', coalesce((select json_object_agg(key, value) from push_state), '{}'));
end $$;

create or replace function push_done(k text, ids bigint[], dead text[], st jsonb default '{}') returns void language plpgsql security definer set search_path = public as $$
begin
  if not push_key_ok(k) then raise exception 'no'; end if;
  update push_queue set sent_at = now() where id = any(ids);
  delete from push_subs where endpoint = any(dead);
  insert into push_state(key, value) select key, value from jsonb_each_text(st)
    on conflict (key) do update set value = excluded.value;
end $$;

create or replace function push_add(k text, p_topic text, p_title text, p_body text, p_url text, p_target text, p_dedupe text) returns void language plpgsql security definer set search_path = public as $$
begin
  if not push_key_ok(k) then raise exception 'no'; end if;
  insert into push_queue(topic, title, body, url, target, dedupe) values (p_topic, p_title, p_body, p_url, p_target, p_dedupe) on conflict (dedupe) do nothing;
end $$;

revoke all on function push_pull(text), push_done(text, bigint[], text[], jsonb), push_add(text, text, text, text, text, text, text) from public;
grant execute on function push_pull(text), push_done(text, bigint[], text[], jsonb), push_add(text, text, text, text, text, text, text) to anon, authenticated;
