-- MyParcelOps: operational snapshot database for the Owner Agent MCP server.
-- SYNTHETIC TRAINING DATA ONLY. Nothing here is real company data.
--
-- Run with sqlcmd (PowerShell, from the project root):
--   sqlcmd -S "localhost\SQLEXPRESS" -E -C -i db\sqlserver\01_create_database.sql

SET NOCOUNT ON;

IF DB_ID(N'MyParcelOps') IS NULL
BEGIN
    CREATE DATABASE MyParcelOps;
END
GO
