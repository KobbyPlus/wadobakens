-- Wadobakens HQ: MVP voting.
-- Ballots are secret: no one can read the ballots table through the app, not voters, not admins.
-- Only the commissioner sees the running tally, and only he can reveal the winner.
-- The vote's settings live in settings under the key 'mvp-<season>'.

create table if not exists mvp_ballots (
  season int not null,
  voter text not null,
  first text not null,
  second text,
  updated_at timestamptz default now(),
  primary key (season, voter)
);
alter table mvp_ballots enable row level security;   -- and no policies: nothing is readable or writable directly
revoke all on mvp_ballots from anon, authenticated;

create or replace function is_commish() returns boolean language sql stable security definer set search_path = public as $$
  select exists(select 1 from profiles p join roles r using (manager_id) where p.user_id = auth.uid() and r.role = 'commissioner') $$;

create or replace function mvp_cfg(p_season int) returns jsonb language sql stable security definer set search_path = public as $$
  select value from settings where key = 'mvp-' || p_season $$;

-- Cast or change your ballot while voting is open.
create or replace function mvp_vote(p_season int, p_first text, p_second text) returns text language plpgsql security definer set search_path = public as $$
declare c jsonb := mvp_cfg(p_season); me text := my_manager(); fin jsonb;
begin
  if me is null then raise exception 'Sign in and claim your team to vote.'; end if;
  if c is null or c->>'status' <> 'open' then raise exception 'Voting is not open.'; end if;
  if c ? 'close_at' and now() > (c->>'close_at')::timestamptz then raise exception 'Voting has closed.'; end if;
  fin := c->'finalists';
  if not fin ? p_first then raise exception 'Pick one of the finalists.'; end if;
  if p_second is not null and (not fin ? p_second or p_second = p_first) then raise exception 'Your second pick has to be a different finalist.'; end if;
  if p_first = me or p_second = me then raise exception 'You can''t vote for yourself.'; end if;
  insert into mvp_ballots(season, voter, first, second, updated_at) values (p_season, me, p_first, p_second, now())
  on conflict (season, voter) do update set first = excluded.first, second = excluded.second, updated_at = now();
  return 'ok';
end $$;

-- Your own ballot (so you can see and change your vote) and how many have voted. Nothing else.
create or replace function mvp_mine(p_season int) returns jsonb language sql stable security definer set search_path = public as $$
  select jsonb_build_object(
    'count', (select count(*) from mvp_ballots where season = p_season),
    'mine', (select jsonb_build_object('first', first, 'second', second) from mvp_ballots where season = p_season and voter = my_manager())) $$;

-- Points: 1st place 3, 2nd place 1. Ties go to the finalist with the higher MVP score (earlier in the finalists list).
create or replace function mvp_totals(p_season int) returns jsonb language sql stable security definer set search_path = public as $$
  select coalesce(jsonb_object_agg(f, jsonb_build_object('pts', pts, 'firsts', firsts)), '{}'::jsonb) from (
    select f.value as f,
      coalesce((select sum(case when b.first = f.value then 3 when b.second = f.value then 1 else 0 end) from mvp_ballots b where b.season = p_season), 0) as pts,
      coalesce((select count(*) from mvp_ballots b where b.season = p_season and b.first = f.value), 0) as firsts
    from jsonb_array_elements_text(mvp_cfg(p_season)->'finalists') f(value)) x $$;

-- The commissioner's live view.
create or replace function mvp_tally(p_season int) returns jsonb language plpgsql stable security definer set search_path = public as $$
begin
  if not is_commish() then raise exception 'Only the commissioner can see the tally.'; end if;
  return jsonb_build_object('totals', mvp_totals(p_season), 'count', (select count(*) from mvp_ballots where season = p_season));
end $$;

-- Commissioner controls: open (with finalists and a closing time), close, reopen, reveal.
create or replace function mvp_admin(p_season int, p_action text, p_finalists jsonb default null, p_close timestamptz default null) returns jsonb language plpgsql security definer set search_path = public as $$
declare c jsonb := coalesce(mvp_cfg(p_season), '{}'::jsonb); t jsonb; w text; best int := -1; bf int := -1; f text;
begin
  if not is_commish() then raise exception 'Only the commissioner can run the MVP vote.'; end if;
  if p_action = 'open' then
    c := c || jsonb_build_object('season', p_season, 'status', 'open', 'opened_at', now());
    if p_finalists is not null then c := c || jsonb_build_object('finalists', p_finalists); end if;
    if p_close is not null then c := c || jsonb_build_object('close_at', p_close); end if;
  elsif p_action = 'close' then c := c || jsonb_build_object('status', 'closed', 'close_at', now());
  elsif p_action = 'reveal' then
    t := mvp_totals(p_season);
    for f in select value from jsonb_array_elements_text(c->'finalists') loop
      if (t->f->>'pts')::int > best or ((t->f->>'pts')::int = best and (t->f->>'firsts')::int > bf) then
        best := (t->f->>'pts')::int; bf := (t->f->>'firsts')::int; w := f; end if;
    end loop;
    c := c || jsonb_build_object('status', 'revealed', 'winner', w, 'totals', t, 'revealed_at', now(),
                                 'voters', (select count(*) from mvp_ballots where season = p_season));
  else raise exception 'Unknown action'; end if;
  insert into settings(key, value, updated_at) values ('mvp-' || p_season, c, now())
  on conflict (key) do update set value = excluded.value, updated_at = now();
  return c;
end $$;

-- The updater opens voting automatically when the regular season ends (push key required).
create or replace function mvp_auto_open(k text, p_season int, p_finalists jsonb, p_close timestamptz) returns void language plpgsql security definer set search_path = public as $$
begin
  if not push_key_ok(k) then raise exception 'no'; end if;
  if mvp_cfg(p_season) is not null then return; end if;
  insert into settings(key, value) values ('mvp-' || p_season,
    jsonb_build_object('season', p_season, 'status', 'open', 'finalists', p_finalists, 'close_at', p_close, 'opened_at', now(), 'auto', true));
end $$;

-- Notifications when voting opens and when the winner is revealed (the name stays a surprise).
create or replace function push_on_mvp() returns trigger language plpgsql security definer set search_path = public as $$
declare s text := new.value->>'status'; y text := new.value->>'season';
begin
  if new.key not like 'mvp-%' or s is null then return new; end if;
  if tg_op = 'UPDATE' and old.value->>'status' = s then return new; end if;
  if s = 'open' then
    insert into push_queue(topic, title, body, url, dedupe) values ('awards', '🗳️ MVP voting is open',
      'Three finalists. One secret ballot. Pick your ' || y || ' MVP.', './#league', 'mvp-open-' || y || '-' || to_char(now(), 'YYYYMMDDHH24MI')) on conflict (dedupe) do nothing;
  elsif s = 'revealed' then
    insert into push_queue(topic, title, body, url, dedupe) values ('awards', '🏆 The ' || y || ' MVP has been revealed',
      'The votes are counted. Tap to see who won.', './#league', 'mvp-reveal-' || y) on conflict (dedupe) do nothing;
  end if;
  return new;
end $$;
drop trigger if exists push_mvp on settings;
create trigger push_mvp after insert or update on settings for each row execute function push_on_mvp();

revoke all on function mvp_vote(int, text, text), mvp_mine(int), mvp_totals(int), mvp_tally(int), mvp_admin(int, text, jsonb, timestamptz), mvp_auto_open(text, int, jsonb, timestamptz) from public;
grant execute on function mvp_vote(int, text, text), mvp_mine(int), mvp_tally(int), mvp_admin(int, text, jsonb, timestamptz) to authenticated;
grant execute on function mvp_auto_open(text, int, jsonb, timestamptz) to anon, authenticated;
grant execute on function is_commish() to anon, authenticated;
