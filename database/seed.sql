-- ============================================================================
-- QueueLess – Smart Token & Service Queue Management System
-- Realistic Sample Seed Data
-- Demo Passwords (hashed with PBKDF2-SHA256):
--   Admin:    admin@queueless.local    / admin123
--   Staff:    staff1@queueless.local   / staff123
--   Customer: customer1@queueless.local / cust123
-- ============================================================================

PRAGMA foreign_keys = ON;

-- 1. USERS (1 Admin, 4 Staff, 16 Customers = 21 users)
INSERT INTO users (user_id, full_name, email, phone, password_hash, role, is_active) VALUES
(1,  'Aarav Mehta',      'admin@queueless.local',      '9800000001', 'pbkdf2:sha256:1000000$asZ2vuyhbBUbfCWm$0fb3a2652f33e4a28be619e1cb3b37bef8eb88f43433cd822b445e6b49cf6b40', 'ADMIN',    1),
(2,  'Priya Nair',       'staff1@queueless.local',     '9800000101', 'pbkdf2:sha256:1000000$WkAE2RNBtfxJKwQh$93fda891137f2f55da27537901f4dc6a8dc58a935af8582ec9f387d3baf84105', 'STAFF',    1),
(3,  'Rohan Verma',      'staff2@queueless.local',     '9800000102', 'pbkdf2:sha256:1000000$WkAE2RNBtfxJKwQh$93fda891137f2f55da27537901f4dc6a8dc58a935af8582ec9f387d3baf84105', 'STAFF',    1),
(4,  'Sneha Kulkarni',   'staff3@queueless.local',     '9800000103', 'pbkdf2:sha256:1000000$WkAE2RNBtfxJKwQh$93fda891137f2f55da27537901f4dc6a8dc58a935af8582ec9f387d3baf84105', 'STAFF',    1),
(5,  'Vikram Joshi',     'staff4@queueless.local',     '9800000104', 'pbkdf2:sha256:1000000$WkAE2RNBtfxJKwQh$93fda891137f2f55da27537901f4dc6a8dc58a935af8582ec9f387d3baf84105', 'STAFF',    1),
(6,  'Ananya Sharma',    'customer1@queueless.local',  '9811110001', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(7,  'Karthik Reddy',    'customer2@queueless.local',  '9811110002', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(8,  'Meera Iyer',       'customer3@queueless.local',  '9811110003', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(9,  'Devansh Patel',    'customer4@queueless.local',  '9811110004', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(10, 'Ishita Gupta',     'customer5@queueless.local',  '9811110005', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(11, 'Siddharth Rao',    'customer6@queueless.local',  '9811110006', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(12, 'Neha Deshmukh',    'customer7@queueless.local',  '9811110007', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(13, 'Arjun Malhotra',   'customer8@queueless.local',  '9811110008', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(14, 'Pooja Krishnan',   'customer9@queueless.local',  '9811110009', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(15, 'Rahul Bose',       'customer10@queueless.local', '9811110010', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(16, 'Divya Menon',      'customer11@queueless.local', '9811110011', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(17, 'Nikhil Kapoor',    'customer12@queueless.local', '9811110012', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(18, 'Tanvi Saxena',     'customer13@queueless.local', '9811110013', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(19, 'Varun Chatterjee', 'customer14@queueless.local', '9811110014', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(20, 'Shruti Hegde',     'customer15@queueless.local', '9811110015', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1),
(21, 'Kabir Sengupta',   'customer16@queueless.local', '9811110016', 'pbkdf2:sha256:1000000$jwPGocna2rOEsMtN$b308c7567c2363f0d3660ba740825db09dd066c09b22b0f6c3f013371edd38ba', 'CUSTOMER', 1);

-- 2. SERVICES (6 services)
INSERT INTO services (service_id, service_name, service_code, description, estimated_duration_mins, is_active) VALUES
(1, 'General Consultation',    'GC', 'Initial inquiry, guidance, and general administrative support.', 15, 1),
(2, 'Document Verification',   'DV', 'Verification of identity, academic, or official records.',      10, 1),
(3, 'Fee Payment',             'FP', 'Tuition, processing, and service fee billing & receipts.',       8, 1),
(4, 'Certificate Collection',  'CC', 'Collection of bonafide, migration, or completion certificates.', 12, 1),
(5, 'Account Assistance',      'AA', 'Portal access, profile updates, and account troubleshooting.',  15, 1),
(6, 'Other Services',          'OS', 'Miscellaneous requests and special approvals.',                 10, 1);

-- 3. COUNTERS (5 counters)
INSERT INTO counters (counter_id, counter_name, location_label, service_id, is_active) VALUES
(1, 'Counter 1', 'Ground Floor - Bay A', 1, 1),
(2, 'Counter 2', 'Ground Floor - Bay B', 2, 1),
(3, 'Counter 3', 'Ground Floor - Bay C', 3, 1),
(4, 'Counter 4', 'First Floor - Bay A',  4, 1),
(5, 'Counter 5', 'First Floor - Bay B',  5, 1);

-- 4. STAFF ASSIGNMENTS (4 active assignments)
INSERT INTO staff_assignments (staff_id, counter_id, assigned_date, is_active) VALUES
(2, 1, date('now', 'localtime'), 1),
(3, 2, date('now', 'localtime'), 1),
(4, 3, date('now', 'localtime'), 1),
(5, 4, date('now', 'localtime'), 1);

-- 5. TOKENS (24 realistic tokens across past days & today)
-- Past 4 days (Historical completed/cancelled/no_show tokens)
INSERT INTO tokens (token_id, token_number, token_date, daily_seq, customer_id, service_id, counter_id, served_by_staff_id, status, created_at, called_at, serving_started_at, completed_at) VALUES
(1,  'GC-001', date('now', 'localtime', '-4 days'), 1, 6,  1, 1, 2, 'COMPLETED', datetime('now', 'localtime', '-4 days', '-3 hours'),  datetime('now', 'localtime', '-4 days', '-172 minutes'), datetime('now', 'localtime', '-4 days', '-170 minutes'), datetime('now', 'localtime', '-4 days', '-158 minutes')),
(2,  'DV-001', date('now', 'localtime', '-4 days'), 2, 7,  2, 2, 3, 'COMPLETED', datetime('now', 'localtime', '-4 days', '-2 hours'),  datetime('now', 'localtime', '-4 days', '-110 minutes'), datetime('now', 'localtime', '-4 days', '-108 minutes'), datetime('now', 'localtime', '-4 days', '-97 minutes')),
(3,  'FP-001', date('now', 'localtime', '-3 days'), 1, 8,  3, 3, 4, 'COMPLETED', datetime('now', 'localtime', '-3 days', '-4 hours'),  datetime('now', 'localtime', '-3 days', '-233 minutes'), datetime('now', 'localtime', '-3 days', '-232 minutes'), datetime('now', 'localtime', '-3 days', '-224 minutes')),
(4,  'CC-001', date('now', 'localtime', '-3 days'), 2, 9,  4, 4, 5, 'CANCELLED', datetime('now', 'localtime', '-3 days', '-3 hours'),  NULL, NULL, datetime('now', 'localtime', '-3 days', '-170 minutes')),
(5,  'AA-001', date('now', 'localtime', '-2 days'), 1, 10, 5, 1, 2, 'COMPLETED', datetime('now', 'localtime', '-2 days', '-5 hours'),  datetime('now', 'localtime', '-2 days', '-288 minutes'), datetime('now', 'localtime', '-2 days', '-286 minutes'), datetime('now', 'localtime', '-2 days', '-271 minutes')),
(6,  'GC-001', date('now', 'localtime', '-2 days'), 2, 6,  1, 1, 2, 'COMPLETED', datetime('now', 'localtime', '-2 days', '-4 hours'),  datetime('now', 'localtime', '-2 days', '-230 minutes'), datetime('now', 'localtime', '-2 days', '-229 minutes'), datetime('now', 'localtime', '-2 days', '-215 minutes')),
(7,  'DV-001', date('now', 'localtime', '-2 days'), 3, 11, 2, 2, 3, 'NO_SHOW',   datetime('now', 'localtime', '-2 days', '-3 hours'),  datetime('now', 'localtime', '-2 days', '-172 minutes'), NULL, datetime('now', 'localtime', '-2 days', '-165 minutes')),
(8,  'FP-001', date('now', 'localtime', '-1 day'),  1, 12, 3, 3, 4, 'COMPLETED', datetime('now', 'localtime', '-1 day',  '-5 hours'),  datetime('now', 'localtime', '-1 day',  '-292 minutes'), datetime('now', 'localtime', '-1 day',  '-290 minutes'), datetime('now', 'localtime', '-1 day',  '-282 minutes')),
(9,  'GC-001', date('now', 'localtime', '-1 day'),  2, 13, 1, 1, 2, 'COMPLETED', datetime('now', 'localtime', '-1 day',  '-4 hours'),  datetime('now', 'localtime', '-1 day',  '-231 minutes'), datetime('now', 'localtime', '-1 day',  '-229 minutes'), datetime('now', 'localtime', '-1 day',  '-216 minutes')),
(10, 'CC-001', date('now', 'localtime', '-1 day'),  3, 14, 4, 4, 5, 'COMPLETED', datetime('now', 'localtime', '-1 day',  '-3 hours'),  datetime('now', 'localtime', '-1 day',  '-170 minutes'), datetime('now', 'localtime', '-1 day',  '-168 minutes'), datetime('now', 'localtime', '-1 day',  '-156 minutes')),
(11, 'DV-001', date('now', 'localtime', '-1 day'),  4, 7,  2, 2, 3, 'COMPLETED', datetime('now', 'localtime', '-1 day',  '-2 hours'),  datetime('now', 'localtime', '-1 day',  '-112 minutes'), datetime('now', 'localtime', '-1 day',  '-110 minutes'), datetime('now', 'localtime', '-1 day',  '-99 minutes')),
(12, 'OS-001', date('now', 'localtime', '-1 day'),  5, 15, 6, 1, 2, 'SKIPPED',   datetime('now', 'localtime', '-1 day',  '-1 hour'),   datetime('now', 'localtime', '-1 day',  '-52 minutes'),  NULL, NULL);

-- Today's tokens (mix of COMPLETED, SERVING, CALLED, WAITING, CANCELLED, NO_SHOW)
INSERT INTO tokens (token_id, token_number, token_date, daily_seq, customer_id, service_id, counter_id, served_by_staff_id, status, created_at, called_at, serving_started_at, completed_at) VALUES
(13, 'GC-001', date('now', 'localtime'), 1,  6,  1, 1, 2, 'COMPLETED', datetime('now', 'localtime', '-120 minutes'), datetime('now', 'localtime', '-114 minutes'), datetime('now', 'localtime', '-112 minutes'), datetime('now', 'localtime', '-99 minutes')),
(14, 'DV-001', date('now', 'localtime'), 2,  7,  2, 2, 3, 'COMPLETED', datetime('now', 'localtime', '-110 minutes'), datetime('now', 'localtime', '-102 minutes'), datetime('now', 'localtime', '-100 minutes'), datetime('now', 'localtime', '-90 minutes')),
(15, 'FP-001', date('now', 'localtime'), 3,  8,  3, 3, 4, 'COMPLETED', datetime('now', 'localtime', '-95 minutes'),  datetime('now', 'localtime', '-89 minutes'),  datetime('now', 'localtime', '-88 minutes'),  datetime('now', 'localtime', '-80 minutes')),
(16, 'CC-001', date('now', 'localtime'), 4,  9,  4, 4, 5, 'COMPLETED', datetime('now', 'localtime', '-80 minutes'),  datetime('now', 'localtime', '-72 minutes'),  datetime('now', 'localtime', '-70 minutes'),  datetime('now', 'localtime', '-58 minutes')),
(17, 'AA-001', date('now', 'localtime'), 5,  10, 5, 1, 2, 'CANCELLED', datetime('now', 'localtime', '-70 minutes'),  NULL, NULL, datetime('now', 'localtime', '-62 minutes')),
(18, 'DV-002', date('now', 'localtime'), 6,  16, 2, 2, 3, 'NO_SHOW',   datetime('now', 'localtime', '-60 minutes'),  datetime('now', 'localtime', '-50 minutes'),  NULL, datetime('now', 'localtime', '-45 minutes')),
(19, 'GC-002', date('now', 'localtime'), 7,  17, 1, 1, 2, 'SERVING',   datetime('now', 'localtime', '-35 minutes'),  datetime('now', 'localtime', '-25 minutes'),  datetime('now', 'localtime', '-23 minutes'),  NULL),
(20, 'DV-003', date('now', 'localtime'), 8,  18, 2, 2, 3, 'CALLED',    datetime('now', 'localtime', '-30 minutes'),  datetime('now', 'localtime', '-5 minutes'),   NULL, NULL),
(21, 'FP-002', date('now', 'localtime'), 9,  19, 3, NULL, NULL, 'WAITING', datetime('now', 'localtime', '-25 minutes'), NULL, NULL, NULL),
(22, 'CC-002', date('now', 'localtime'), 10, 11, 4, NULL, NULL, 'WAITING', datetime('now', 'localtime', '-18 minutes'), NULL, NULL, NULL),
(23, 'GC-003', date('now', 'localtime'), 11, 12, 1, NULL, NULL, 'WAITING', datetime('now', 'localtime', '-12 minutes'), NULL, NULL, NULL),
(24, 'AA-002', date('now', 'localtime'), 12, 13, 5, NULL, NULL, 'WAITING', datetime('now', 'localtime', '-6 minutes'),  NULL, NULL, NULL);
-- Note: Customers 20 (Shruti Hegde) and 21 (Kabir Sengupta) have no tokens yet (useful for NOT EXISTS / LEFT JOIN lab queries).

-- 6. APPOINTMENTS (7 appointments)
INSERT INTO appointments (appointment_id, customer_id, service_id, counter_id, appointment_date, time_slot, status, notes) VALUES
(1, 6,  1, 1, date('now', 'localtime'),              '09:30-10:00', 'COMPLETED', 'Routine academic consultation'),
(2, 7,  2, 2, date('now', 'localtime'),              '10:00-10:30', 'CONFIRMED', 'Passport & ID verification'),
(3, 8,  3, 3, date('now', 'localtime'),              '11:00-11:30', 'PENDING',   'Semester fee clearance'),
(4, 9,  4, 4, date('now', 'localtime', '+1 day'),    '10:00-10:30', 'CONFIRMED', 'Bonafide certificate pickup'),
(5, 10, 5, 5, date('now', 'localtime', '+1 day'),    '14:00-14:30', 'PENDING',   'Account recovery assistance'),
(6, 14, 1, 1, date('now', 'localtime', '+2 days'),   '11:30-12:00', 'CONFIRMED', 'Follow-up consultation'),
(7, 15, 2, 2, date('now', 'localtime', '-1 day'),    '15:00-15:30', 'CANCELLED', 'Customer rescheduled');

-- 7. FEEDBACK (only for COMPLETED tokens)
INSERT INTO feedback (token_id, customer_id, service_id, rating, comments) VALUES
(1,  6,  1, 5, 'Very smooth and quick consultation.'),
(2,  7,  2, 4, 'Document verification was fast and polite.'),
(3,  8,  3, 5, 'No waiting hassle at the fee counter.'),
(5,  10, 5, 4, 'Helpful staff, issue resolved in one visit.'),
(8,  12, 3, 5, 'Receipt issued immediately.'),
(9,  13, 1, 4, 'Clear guidance, minimal wait.'),
(13, 6,  1, 5, 'Great digital token system!'),
(14, 7,  2, 4, 'Counter 2 staff was very efficient.'),
(15, 8,  3, 5, 'Quick service and accurate queue updates.');

-- 8. NOTIFICATIONS
INSERT INTO notifications (user_id, title, message, notif_type, is_read, related_token_id, related_appointment_id) VALUES
(6,  'Token GC-001 Completed',    'Your service for token GC-001 has been completed.',                 'SERVICE_COMPLETED',     1, 13, NULL),
(7,  'Token DV-001 Completed',    'Your service for token DV-001 has been completed.',                 'SERVICE_COMPLETED',     1, 14, NULL),
(17, 'Token GC-002 Now Serving',  'Token GC-002 is currently being served at Counter 1.',              'TOKEN_CALLED',          0, 19, NULL),
(18, 'Token DV-003 Called',       'Please proceed to Counter 2 for token DV-003.',                     'TOKEN_CALLED',          0, 20, NULL),
(19, 'Token FP-002 Generated',    'Your token FP-002 has been generated for Fee Payment.',             'TOKEN_GENERATED',       0, 21, NULL),
(7,  'Appointment Confirmed',     'Your appointment on today (10:00-10:30) at Counter 2 is confirmed.', 'APPOINTMENT_CONFIRMED', 0, NULL, 2),
(15, 'Appointment Cancelled',     'Your appointment for yesterday (15:00-15:30) was cancelled.',       'APPOINTMENT_CANCELLED', 1, NULL, 7);

-- 9. SETTINGS
INSERT INTO settings (setting_key, setting_value, description) VALUES
('centre_name',              'QueueLess Civic & Campus Service Centre', 'Display name of the service centre'),
('operating_hours',          '09:00 AM - 05:00 PM (Mon - Sat)',         'Working hours of the centre'),
('max_active_tokens_user',   '3',                                       'Maximum simultaneous active tokens per customer'),
('poll_interval_seconds',    '5',                                       'Live queue auto-refresh interval in seconds'),
('default_slot_duration',    '30',                                      'Default appointment time slot length in minutes');
