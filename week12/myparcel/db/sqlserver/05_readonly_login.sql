-- Create the read-only SQL login used by the MyParcel MCP server.
-- LOCAL DEMO CREDENTIAL ONLY (synthetic project, loopback SQL Server).
-- Run as a server administrator (Windows auth with -E).
--
--   sqlcmd -S "localhost\SQLEXPRESS" -E -C -i db\sqlserver\05_readonly_login.sql
--
-- The MCP server connects with this login and can only SELECT from schema ops.
-- Any INSERT/UPDATE/DELETE/DDL attempt must fail.
USE master;
GO

IF NOT EXISTS (SELECT 1 FROM sys.sql_logins WHERE name = N'myparcel_mcp_ro')
BEGIN
    CREATE LOGIN myparcel_mcp_ro
        WITH PASSWORD = N'MyParcelRo!Local2026',
             CHECK_POLICY = OFF,
             CHECK_EXPIRATION = OFF;
END
GO

USE MyParcelOps;
GO

IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'myparcel_mcp_ro')
BEGIN
    CREATE USER myparcel_mcp_ro FOR LOGIN myparcel_mcp_ro;
END
GO

GRANT SELECT ON SCHEMA::ops TO myparcel_mcp_ro;
GO
