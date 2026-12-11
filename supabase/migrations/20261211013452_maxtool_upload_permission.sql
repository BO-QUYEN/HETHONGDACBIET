begin;
insert into admin_core.permissions (code) values ('maxtool.upload') on conflict do nothing;
insert into admin_core.role_permissions (role_code, permission_code)
values ('super_admin', 'maxtool.upload') on conflict do nothing;
commit;
