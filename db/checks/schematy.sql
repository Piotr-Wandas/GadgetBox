-- GB-13: schematy hurtowni, liczba tabel i role, które mają do nich dostęp.
SELECT n.nspname AS schemat,
       (SELECT count(*) FROM pg_tables AS t WHERE t.schemaname = n.nspname) AS tabele,
       (SELECT string_agg(r.rolname, ', ' ORDER BY r.rolname) FROM pg_roles AS r
        WHERE r.rolname IN ('gb_loader', 'gb_transform', 'gb_reader', 'gb_category_manager', 'gb_marketing')
          AND has_schema_privilege(r.oid, n.oid, 'USAGE')) AS role_z_dostepem
FROM pg_namespace AS n
WHERE n.nspname IN ('staging', 'core', 'mart')
ORDER BY array_position(ARRAY['staging', 'core', 'mart'], n.nspname::text);
