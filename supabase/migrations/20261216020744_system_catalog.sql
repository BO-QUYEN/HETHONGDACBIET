begin;
alter table admin_core.roles
 add column name text,
 add column description text not null default '',
 add column is_active boolean not null default true,
 add column created_at timestamptz not null default now(),
 add column updated_at timestamptz not null default now(),
 add constraint super_admin_active check (code <> 'super_admin' or is_active);
update admin_core.roles set name = case when code='super_admin' then 'Super Admin' else code end;
alter table admin_core.roles alter column name set not null;
create unique index roles_name_folded on admin_core.roles(lower(name));
create table admin_core.menus (
 id bigint generated always as identity primary key,
 parent_id bigint references admin_core.menus on delete restrict,
 code text not null unique,
 name text not null,
 icon text not null default 'audit',
 path text unique,
 node_type text not null check (node_type in ('folder','page')),
 sort_order integer not null default 0,
 is_active boolean not null default true,
 protected boolean not null default false,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 check ((node_type = 'folder') = (path is null)),
 check (parent_id is distinct from id)
);
create index menus_parent_order on admin_core.menus(parent_id, sort_order, id);
create table admin_core.role_menus (
 role_code text references admin_core.roles on delete cascade,
 menu_id bigint references admin_core.menus on delete cascade,
 primary key (role_code, menu_id)
);
create index role_menus_menu on admin_core.role_menus(menu_id);
alter table admin_core.menus enable row level security;
alter table admin_core.role_menus enable row level security;
create policy backend_access on admin_core.menus to admin_app using (true) with check (true);
create policy backend_access on admin_core.role_menus to admin_app using (true) with check (true);
grant select, insert, update, delete on admin_core.menus to admin_app;
grant select, insert, delete on admin_core.role_menus to admin_app;
grant insert, delete on admin_core.roles to admin_app;
grant update (name,description,is_active,updated_at) on admin_core.roles to admin_app;
grant insert, delete on admin_core.user_roles to admin_app;
grant delete on admin_core.role_permissions to admin_app;
grant insert (username,full_name,password_hash) on admin_core.users to admin_app;
grant delete on admin_core.users to admin_app;
grant update (active) on admin_core.users to admin_app;
alter table admin_core.audit_logs add column target text,
 add column before_state jsonb, add column after_state jsonb;
grant usage on sequence admin_core.menus_id_seq to admin_app;

insert into admin_core.menus(code,name,icon,path,node_type,sort_order,protected) values
 ('dashboard','Tổng quan','dashboard','/','page',10,true),
 ('audit','Nhật ký sử dụng','audit','/audit','page',20,true),
 ('system','Quản trị hệ thống','shield',null,'folder',30,true),
 ('browser','Trình duyệt','audit',null,'folder',40,true),
 ('maxtool','Max tool','audit','/maxtool','page',50,true);
insert into admin_core.menus(parent_id,code,name,icon,path,node_type,sort_order,protected)
select p.id, c.code,c.name,c.icon,c.path,'page',c.position,true
from (values
 ('system','account','Tài khoản','users','/account',10),
 ('system','catalog','Danh mục','audit','/system/catalog',20),
 ('system','roles','Nhóm quyền','shield','/system/roles',30),
 ('system','assignments','Phân quyền','users','/system/assignments',40),
 ('system','system_logs','Nhật ký hệ thống','audit','/system/logs',50),
 ('browser','eoffice','Quản lý văn bản','audit','/browser/eoffice',10)
) c(parent,code,name,icon,path,position)
join admin_core.menus p on p.code=c.parent;
insert into admin_core.role_menus
select rp.role_code,m.id
from admin_core.role_permissions rp
join (values ('dashboard.read','dashboard'),('audit.read','audit'),('account.manage','account'),
             ('browser.eoffice','eoffice')) legacy(permission,code)
on legacy.permission=rp.permission_code
join admin_core.menus m using(code);

-- Max tool previously required only a valid session.
insert into admin_core.roles(code,name,description)
values ('legacy_maxtool','Truy cập Max tool kế thừa','Quyền Max tool của các tài khoản đã tồn tại trước migration.');
insert into admin_core.role_menus
select 'legacy_maxtool',m.id from admin_core.menus m where m.code='maxtool';
insert into admin_core.user_roles
select id,'legacy_maxtool' from admin_core.users on conflict do nothing;
commit;
