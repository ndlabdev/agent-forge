-- Seed data for MCP test server (local dev)
-- Requires: scripts/mcp_test_server.py running on port 8765
-- User ID: 48cc23fb-c391-4ab8-a9ea-3793ad5a17b2

-- Delete existing test MCP servers for this user (clean slate)
DELETE FROM mcp_server_tools WHERE server_id IN (
    SELECT id FROM mcp_servers WHERE user_id = '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2'
);
DELETE FROM mcp_servers WHERE user_id = '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2';

-- Server 1: Local Dev Tools (streamable_http, no auth — the test server)
INSERT INTO mcp_servers (id, user_id, org_id, name, url, transport, auth_type, auth_config_encrypted, headers, is_active, last_error, created_at, updated_at)
VALUES (
    'a1b2c3d4-0001-4000-8000-000000000001',
    '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2',
    NULL,
    'Local Dev Tools',
    'http://host.docker.internal:8765/mcp',
    'streamable_http',
    NULL,
    NULL,
    '{}',
    true,
    NULL,
    NOW() - INTERVAL '3 days',
    NOW() - INTERVAL '1 hour'
);

-- Pre-populate tools for Server 1 (matches mcp_test_server.py)
INSERT INTO mcp_server_tools (id, server_id, name, description, input_schema, is_enabled, created_at, updated_at) VALUES
('t001-0001-4000-8000-000000000001', 'a1b2c3d4-0001-4000-8000-000000000001', 'calculator',
 'Evaluate a mathematical expression. Supports +, -, *, /, **, sqrt, abs, sin, cos, tan, log, pi, e.',
 '{"type":"object","properties":{"expression":{"type":"string","description":"Math expression to evaluate, e.g. ''2 + 3 * 4'' or ''sqrt(16)''"}},"required":["expression"]}',
 true, NOW() - INTERVAL '2 days', NOW() - INTERVAL '2 days'),

('t001-0002-4000-8000-000000000002', 'a1b2c3d4-0001-4000-8000-000000000001', 'current_datetime',
 'Get the current date and time in a specified timezone offset or UTC.',
 '{"type":"object","properties":{"format":{"type":"string","description":"Python strftime format string. Default: ''%Y-%m-%d %H:%M:%S UTC''","default":"%Y-%m-%d %H:%M:%S UTC"}},"required":[]}',
 true, NOW() - INTERVAL '2 days', NOW() - INTERVAL '2 days'),

('t001-0003-4000-8000-000000000003', 'a1b2c3d4-0001-4000-8000-000000000001', 'echo',
 'Echo back the input message. Useful for testing MCP connectivity.',
 '{"type":"object","properties":{"message":{"type":"string","description":"The message to echo back"}},"required":["message"]}',
 true, NOW() - INTERVAL '2 days', NOW() - INTERVAL '2 days'),

('t001-0004-4000-8000-000000000004', 'a1b2c3d4-0001-4000-8000-000000000001', 'generate_uuid',
 'Generate one or more random UUIDs (v4).',
 '{"type":"object","properties":{"count":{"type":"integer","description":"Number of UUIDs to generate (1-10). Default: 1","default":1,"minimum":1,"maximum":10}},"required":[]}',
 true, NOW() - INTERVAL '2 days', NOW() - INTERVAL '2 days'),

('t001-0005-4000-8000-000000000005', 'a1b2c3d4-0001-4000-8000-000000000001', 'word_counter',
 'Count words, characters, sentences, and lines in a text.',
 '{"type":"object","properties":{"text":{"type":"string","description":"The text to analyze"}},"required":["text"]}',
 true, NOW() - INTERVAL '2 days', NOW() - INTERVAL '2 days'),

('t001-0006-4000-8000-000000000006', 'a1b2c3d4-0001-4000-8000-000000000001', 'json_formatter',
 'Format, validate, or minify a JSON string.',
 '{"type":"object","properties":{"json_string":{"type":"string","description":"The JSON string to process"},"action":{"type":"string","enum":["prettify","minify","validate"],"description":"Action: prettify (indent), minify (compact), or validate (check syntax). Default: prettify","default":"prettify"}},"required":["json_string"]}',
 false, NOW() - INTERVAL '2 days', NOW() - INTERVAL '2 days');

-- Server 2: Inactive server (simulates a server that was disabled)
INSERT INTO mcp_servers (id, user_id, org_id, name, url, transport, auth_type, auth_config_encrypted, headers, is_active, last_error, created_at, updated_at)
VALUES (
    'a1b2c3d4-0002-4000-8000-000000000002',
    '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2',
    NULL,
    'Old Weather API',
    'https://weather-mcp.example.com/sse',
    'sse',
    'bearer',
    NULL,
    '{}',
    false,
    'Connection timed out after 15s',
    NOW() - INTERVAL '30 days',
    NOW() - INTERVAL '7 days'
);
