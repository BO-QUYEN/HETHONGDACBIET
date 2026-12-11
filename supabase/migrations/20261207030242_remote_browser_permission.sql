begin;

insert into admin_core.permissions (code)
values ('browser.eoffice')
on conflict do nothing;

insert into admin_core.role_permissions (role_code, permission_code)
values ('super_admin', 'browser.eoffice')
on conflict do nothing;

commit;
