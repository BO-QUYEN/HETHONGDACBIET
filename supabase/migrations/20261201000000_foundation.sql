begin;
create schema admin_core;
revoke all on schema admin_core from public;

do $$
begin
  if not exists (select from pg_roles where rolname = 'admin_app') then
    create role admin_app nologin;
  end if;
end
$$;

set local search_path = admin_core, pg_catalog;
create table users (
  id uuid primary key default gen_random_uuid(),
  username text unique not null check (username ~ '^[a-z0-9_.-]{3,64}$'),
  full_name text not null check (length(full_name) between 1 and 120),
  password_hash text not null,
  active boolean not null default true check (username <> 'admin' or active),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  last_login_at timestamptz
);
create table roles (code text primary key);
create table permissions (code text primary key);
create table user_roles (
  user_id uuid references users on delete cascade,
  role_code text references roles,
  primary key (user_id, role_code)
);
create table role_permissions (
  role_code text references roles,
  permission_code text references permissions,
  primary key (role_code, permission_code)
);
create table sessions (
  token_hash bytea primary key,
  user_id uuid not null references users on delete cascade,
  expires_at timestamptz not null
);
create index sessions_user_idx on sessions (user_id);
create index sessions_expiry_idx on sessions (expires_at);
create table login_limits (
  client text primary key,
  attempts integer not null check (attempts > 0),
  window_start timestamptz not null
);
create table audit_logs (
  id bigint generated always as identity primary key,
  user_id uuid references users on delete set null,
  username text,
  occurred_at timestamptz not null default now(),
  module text not null,
  action text not null,
  description text not null,
  result text not null check (result in ('success', 'failure')),
  severity text not null check (severity in ('info', 'warning', 'error')),
  request_id uuid not null
);
create index audit_date_idx on audit_logs (occurred_at desc, id desc);
create index audit_user_idx on audit_logs (lower(username), occurred_at desc);
create index audit_action_idx on audit_logs (action, occurred_at desc);
create table system_settings (key text primary key, value jsonb not null);

insert into roles values ('super_admin');
insert into permissions values ('dashboard.read'), ('audit.read'), ('audit.export'), ('account.manage');
insert into role_permissions select 'super_admin', code from permissions;

grant usage on schema admin_core to admin_app;
grant select on users, roles, permissions, user_roles, role_permissions to admin_app;
grant update (full_name, password_hash, updated_at, last_login_at) on users to admin_app;
grant select, insert, delete on sessions to admin_app;
grant select, insert, update, delete on login_limits to admin_app;
grant select, insert on audit_logs to admin_app;
grant usage on sequence audit_logs_id_seq to admin_app;

do $$
declare table_name text;
begin
  foreach table_name in array array['users', 'roles', 'permissions', 'user_roles',
    'role_permissions', 'sessions', 'login_limits', 'audit_logs', 'system_settings']
  loop
    execute format('alter table admin_core.%I enable row level security', table_name);
    if table_name <> 'system_settings' then
      execute format('create policy backend_access on admin_core.%I to admin_app using (true) with check (true)', table_name);
    end if;
  end loop;
end
$$;
commit;
