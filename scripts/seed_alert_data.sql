-- Seed data for Monitoring & Alerts feature
-- User: 48cc23fb-c391-4ab8-a9ea-3793ad5a17b2

-- Clean up existing alert data for this user
DELETE FROM alert_events WHERE user_id = '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2';
DELETE FROM alert_rules WHERE user_id = '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2';

-- ── Alert Rules ──────────────────────────────────────────────

-- Rule 1: High error rate on SEO Analyzer (active, recently triggered)
INSERT INTO alert_rules (id, user_id, agent_id, name, metric, operator, threshold, window_minutes, cooldown_minutes, channel_in_app, channel_email, is_active, last_triggered_at, created_at, updated_at)
VALUES (
  'ar-0001-0001-0001-000000000001',
  '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2',
  'c8338c4e-12bd-48bc-923e-ffe49a61a90f',
  'High error rate on SEO Analyzer',
  'error_rate', 'gt', 25.0,
  60, 30,
  true, true, true,
  NOW() - INTERVAL '2 hours',
  NOW() - INTERVAL '14 days',
  NOW() - INTERVAL '2 hours'
);

-- Rule 2: Cost spike on Research Agent (active, never triggered)
INSERT INTO alert_rules (id, user_id, agent_id, name, metric, operator, threshold, window_minutes, cooldown_minutes, channel_in_app, channel_email, is_active, last_triggered_at, created_at, updated_at)
VALUES (
  'ar-0001-0001-0001-000000000002',
  '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2',
  '8c01d90c-20ef-4937-a8de-e5c86857f632',
  'Cost spike on Research Agent',
  'cost_per_day', 'gt', 5.00,
  1440, 60,
  true, false, true,
  NULL,
  NOW() - INTERVAL '10 days',
  NOW() - INTERVAL '10 days'
);

-- Rule 3: Consecutive failures on all agents (active, triggered recently)
INSERT INTO alert_rules (id, user_id, agent_id, name, metric, operator, threshold, window_minutes, cooldown_minutes, channel_in_app, channel_email, is_active, last_triggered_at, created_at, updated_at)
VALUES (
  'ar-0001-0001-0001-000000000003',
  '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2',
  NULL,
  'Consecutive failures (all agents)',
  'consecutive_failures', 'gte', 3,
  60, 120,
  true, true, true,
  NOW() - INTERVAL '5 hours',
  NOW() - INTERVAL '7 days',
  NOW() - INTERVAL '5 hours'
);

-- Rule 4: Slow response on Email Drafter (active, never triggered)
INSERT INTO alert_rules (id, user_id, agent_id, name, metric, operator, threshold, window_minutes, cooldown_minutes, channel_in_app, channel_email, is_active, last_triggered_at, created_at, updated_at)
VALUES (
  'ar-0001-0001-0001-000000000004',
  '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2',
  '05553526-f071-4fdc-9524-70ef79987dc1',
  'Slow response on Email Drafter',
  'avg_duration', 'gt', 30000,
  120, 60,
  true, false, true,
  NULL,
  NOW() - INTERVAL '5 days',
  NOW() - INTERVAL '5 days'
);

-- Rule 5: High run count on PDF Report Analyzer (paused)
INSERT INTO alert_rules (id, user_id, agent_id, name, metric, operator, threshold, window_minutes, cooldown_minutes, channel_in_app, channel_email, is_active, last_triggered_at, created_at, updated_at)
VALUES (
  'ar-0001-0001-0001-000000000005',
  '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2',
  '2e40daf7-f78c-49ba-a569-766ee626d253',
  'High run count on PDF Analyzer',
  'run_count', 'gt', 50,
  60, 60,
  true, false, false,
  NOW() - INTERVAL '3 days',
  NOW() - INTERVAL '12 days',
  NOW() - INTERVAL '1 day'
);

-- Rule 6: Low error rate alert (active, inverted threshold)
INSERT INTO alert_rules (id, user_id, agent_id, name, metric, operator, threshold, window_minutes, cooldown_minutes, channel_in_app, channel_email, is_active, last_triggered_at, created_at, updated_at)
VALUES (
  'ar-0001-0001-0001-000000000006',
  '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2',
  'adcc6efc-9257-4d3b-a163-69bb238874f5',
  'Price Checker error monitoring',
  'error_rate', 'gt', 10.0,
  30, 15,
  true, true, true,
  NOW() - INTERVAL '45 minutes',
  NOW() - INTERVAL '3 days',
  NOW() - INTERVAL '45 minutes'
);

-- ── Alert Events (History) — 35 events for pagination testing ──

INSERT INTO alert_events (id, rule_id, user_id, agent_id, metric, metric_value, threshold, operator, message, created_at)
VALUES
-- Recent: Price Checker error rate (Rule 6)
('ae-0001-0001-0001-000000000001', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 22.1, 10.0, 'gt', 'Error rate for Price Checker is 22.1% (> 10.0% threshold)', NOW() - INTERVAL '15 minutes'),
('ae-0001-0001-0001-000000000002', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 18.2, 10.0, 'gt', 'Error rate for Price Checker is 18.2% (> 10.0% threshold)', NOW() - INTERVAL '45 minutes'),
('ae-0001-0001-0001-000000000003', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 15.4, 10.0, 'gt', 'Error rate for Price Checker is 15.4% (> 10.0% threshold)', NOW() - INTERVAL '3 hours'),

-- SEO Analyzer error rate (Rule 1)
('ae-0001-0001-0001-000000000004', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 42.5, 25.0, 'gt', 'Error rate for SEO Analyzer is 42.5% (> 25.0% threshold)', NOW() - INTERVAL '2 hours'),
('ae-0001-0001-0001-000000000005', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 38.9, 25.0, 'gt', 'Error rate for SEO Analyzer is 38.9% (> 25.0% threshold)', NOW() - INTERVAL '4 hours'),

-- Consecutive failures (Rule 3)
('ae-0001-0001-0001-000000000006', 'ar-0001-0001-0001-000000000003', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', NULL, 'consecutive_failures', 5, 3, 'gte', 'Consecutive failures for All agents is 5 (>= 3 threshold)', NOW() - INTERVAL '5 hours'),

-- More SEO Analyzer
('ae-0001-0001-0001-000000000007', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 33.3, 25.0, 'gt', 'Error rate for SEO Analyzer is 33.3% (> 25.0% threshold)', NOW() - INTERVAL '6 hours'),

-- Price Checker continued
('ae-0001-0001-0001-000000000008', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 12.1, 10.0, 'gt', 'Error rate for Price Checker is 12.1% (> 10.0% threshold)', NOW() - INTERVAL '8 hours'),
('ae-0001-0001-0001-000000000009', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 14.7, 10.0, 'gt', 'Error rate for Price Checker is 14.7% (> 10.0% threshold)', NOW() - INTERVAL '10 hours'),
('ae-0001-0001-0001-000000000010', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 11.3, 10.0, 'gt', 'Error rate for Price Checker is 11.3% (> 10.0% threshold)', NOW() - INTERVAL '12 hours'),

-- SEO Analyzer older events
('ae-0001-0001-0001-000000000011', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 28.6, 25.0, 'gt', 'Error rate for SEO Analyzer is 28.6% (> 25.0% threshold)', NOW() - INTERVAL '1 day'),
('ae-0001-0001-0001-000000000012', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 31.2, 25.0, 'gt', 'Error rate for SEO Analyzer is 31.2% (> 25.0% threshold)', NOW() - INTERVAL '1 day 4 hours'),
('ae-0001-0001-0001-000000000013', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 27.8, 25.0, 'gt', 'Error rate for SEO Analyzer is 27.8% (> 25.0% threshold)', NOW() - INTERVAL '1 day 8 hours'),

-- Consecutive failures older
('ae-0001-0001-0001-000000000014', 'ar-0001-0001-0001-000000000003', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', NULL, 'consecutive_failures', 4, 3, 'gte', 'Consecutive failures for All agents is 4 (>= 3 threshold)', NOW() - INTERVAL '1 day 12 hours'),
('ae-0001-0001-0001-000000000015', 'ar-0001-0001-0001-000000000003', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', NULL, 'consecutive_failures', 3, 3, 'gte', 'Consecutive failures for All agents is 3 (>= 3 threshold)', NOW() - INTERVAL '2 days'),

-- Price Checker older
('ae-0001-0001-0001-000000000016', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 16.5, 10.0, 'gt', 'Error rate for Price Checker is 16.5% (> 10.0% threshold)', NOW() - INTERVAL '2 days 2 hours'),
('ae-0001-0001-0001-000000000017', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 13.9, 10.0, 'gt', 'Error rate for Price Checker is 13.9% (> 10.0% threshold)', NOW() - INTERVAL '2 days 6 hours'),

-- SEO Analyzer even older
('ae-0001-0001-0001-000000000018', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 35.1, 25.0, 'gt', 'Error rate for SEO Analyzer is 35.1% (> 25.0% threshold)', NOW() - INTERVAL '2 days 12 hours'),
('ae-0001-0001-0001-000000000019', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 29.4, 25.0, 'gt', 'Error rate for SEO Analyzer is 29.4% (> 25.0% threshold)', NOW() - INTERVAL '3 days'),

-- PDF Analyzer run count (Rule 5)
('ae-0001-0001-0001-000000000020', 'ar-0001-0001-0001-000000000005', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', '2e40daf7-f78c-49ba-a569-766ee626d253', 'run_count', 72, 50, 'gt', 'Run count for PDF Report Analyzer is 72 (> 50 threshold)', NOW() - INTERVAL '3 days'),
('ae-0001-0001-0001-000000000021', 'ar-0001-0001-0001-000000000005', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', '2e40daf7-f78c-49ba-a569-766ee626d253', 'run_count', 65, 50, 'gt', 'Run count for PDF Report Analyzer is 65 (> 50 threshold)', NOW() - INTERVAL '3 days 8 hours'),

-- Consecutive failures week-old
('ae-0001-0001-0001-000000000022', 'ar-0001-0001-0001-000000000003', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', NULL, 'consecutive_failures', 6, 3, 'gte', 'Consecutive failures for All agents is 6 (>= 3 threshold)', NOW() - INTERVAL '4 days'),
('ae-0001-0001-0001-000000000023', 'ar-0001-0001-0001-000000000003', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', NULL, 'consecutive_failures', 3, 3, 'gte', 'Consecutive failures for All agents is 3 (>= 3 threshold)', NOW() - INTERVAL '4 days 6 hours'),

-- Price Checker older batch
('ae-0001-0001-0001-000000000024', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 19.8, 10.0, 'gt', 'Error rate for Price Checker is 19.8% (> 10.0% threshold)', NOW() - INTERVAL '4 days 12 hours'),
('ae-0001-0001-0001-000000000025', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 11.6, 10.0, 'gt', 'Error rate for Price Checker is 11.6% (> 10.0% threshold)', NOW() - INTERVAL '5 days'),

-- PDF Analyzer older
('ae-0001-0001-0001-000000000026', 'ar-0001-0001-0001-000000000005', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', '2e40daf7-f78c-49ba-a569-766ee626d253', 'run_count', 58, 50, 'gt', 'Run count for PDF Report Analyzer is 58 (> 50 threshold)', NOW() - INTERVAL '5 days'),
('ae-0001-0001-0001-000000000027', 'ar-0001-0001-0001-000000000005', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', '2e40daf7-f78c-49ba-a569-766ee626d253', 'run_count', 54, 50, 'gt', 'Run count for PDF Report Analyzer is 54 (> 50 threshold)', NOW() - INTERVAL '6 days'),

-- SEO Analyzer oldest batch
('ae-0001-0001-0001-000000000028', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 40.2, 25.0, 'gt', 'Error rate for SEO Analyzer is 40.2% (> 25.0% threshold)', NOW() - INTERVAL '6 days'),
('ae-0001-0001-0001-000000000029', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 26.3, 25.0, 'gt', 'Error rate for SEO Analyzer is 26.3% (> 25.0% threshold)', NOW() - INTERVAL '7 days'),

-- Consecutive failures oldest
('ae-0001-0001-0001-000000000030', 'ar-0001-0001-0001-000000000003', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', NULL, 'consecutive_failures', 4, 3, 'gte', 'Consecutive failures for All agents is 4 (>= 3 threshold)', NOW() - INTERVAL '7 days 12 hours'),

-- Price Checker oldest batch
('ae-0001-0001-0001-000000000031', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 17.3, 10.0, 'gt', 'Error rate for Price Checker is 17.3% (> 10.0% threshold)', NOW() - INTERVAL '8 days'),
('ae-0001-0001-0001-000000000032', 'ar-0001-0001-0001-000000000006', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'adcc6efc-9257-4d3b-a163-69bb238874f5', 'error_rate', 14.1, 10.0, 'gt', 'Error rate for Price Checker is 14.1% (> 10.0% threshold)', NOW() - INTERVAL '9 days'),

-- SEO Analyzer 2 weeks ago
('ae-0001-0001-0001-000000000033', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 37.8, 25.0, 'gt', 'Error rate for SEO Analyzer is 37.8% (> 25.0% threshold)', NOW() - INTERVAL '10 days'),
('ae-0001-0001-0001-000000000034', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 30.5, 25.0, 'gt', 'Error rate for SEO Analyzer is 30.5% (> 25.0% threshold)', NOW() - INTERVAL '12 days'),
('ae-0001-0001-0001-000000000035', 'ar-0001-0001-0001-000000000001', '48cc23fb-c391-4ab8-a9ea-3793ad5a17b2', 'c8338c4e-12bd-48bc-923e-ffe49a61a90f', 'error_rate', 26.9, 25.0, 'gt', 'Error rate for SEO Analyzer is 26.9% (> 25.0% threshold)', NOW() - INTERVAL '13 days');
