-- Sample data for manual testing.  Run:  mysql -u root -p coupon_db < scripts/seed_data.sql
USE coupon_db;

INSERT IGNORE INTO users (user_id, username, is_active) VALUES
  ('user-123', 'Alice', 1),
  ('user-456', 'Bob',   1),
  ('user-789', 'Carol', 1);

INSERT IGNORE INTO coupons (coupon_code, discount_percentage, is_active) VALUES
  ('WELCOME100', 100.00, 1),   -- active, open to every user
  ('EXPIRED100', 100.00, 0),   -- inactive
  ('VIP100',     100.00, 1);   -- active, restricted to user-123 (see allow-list below)

INSERT IGNORE INTO coupon_allowed_users (coupon_id, user_id)
SELECT c.id, u.id FROM coupons c JOIN users u ON u.user_id = 'user-123' WHERE c.coupon_code = 'VIP100';
