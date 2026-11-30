-- Sportsbook rules from the commissioner: featured games only, one bet per week, $10 to $30.
alter table lines add column if not exists label text;
insert into settings(key, value) values ('book', '{"stake":25,"min":10,"max":30}')
  on conflict (key) do update set value = excluded.value;
drop policy if exists i on bets;
create policy i on bets for insert with check (
  manager_id = my_manager()
  and exists(select 1 from lines l where l.id = line_id and l.status = 'open')
  and stake >= coalesce((select (value->>'min')::int from settings where key = 'book'), 1)
  and stake <= coalesce((select (value->>'max')::int from settings where key = 'book'), 1000)
  and not exists(
    select 1 from bets b join lines lb on lb.id = b.line_id join lines ln on ln.id = bets.line_id
    where b.manager_id = my_manager() and lb.season = ln.season and lb.week = ln.week)
);
