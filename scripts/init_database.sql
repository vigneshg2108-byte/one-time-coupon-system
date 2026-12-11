-- One-Time Coupon System: database + schema (MySQL 8+, InnoDB, utf8mb4)
-- Run:  mysql -u root -p < scripts/init_database.sql

CREATE DATABASE IF NOT EXISTS coupon_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE coupon_db;

CREATE TABLE IF NOT EXISTS users (
  id          INT          NOT NULL AUTO_INCREMENT,
  user_id     VARCHAR(64)  CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,  -- public id, case-sensitive
  username    VARCHAR(100) NOT NULL,
  is_active   TINYINT(1)   NOT NULL DEFAULT 1,
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_user_id (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS coupons (
  id                   INT           NOT NULL AUTO_INCREMENT,
  coupon_code          VARCHAR(64)   NOT NULL,
  discount_percentage  DECIMAL(5,2)  NOT NULL DEFAULT 100.00,
  is_active            TINYINT(1)    NOT NULL DEFAULT 1,
  created_at           DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_coupons_coupon_code (coupon_code),
  CONSTRAINT ck_coupons_percentage CHECK (discount_percentage >= 0 AND discount_percentage <= 100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Optional allow-list: a coupon with NO rows here is open to every active user.
CREATE TABLE IF NOT EXISTS coupon_allowed_users (
  id         INT NOT NULL AUTO_INCREMENT,
  coupon_id  INT NOT NULL,
  user_id    INT NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_allowed_coupon_user (coupon_id, user_id),
  KEY ix_allowed_user_id (user_id),
  CONSTRAINT fk_allowed_coupon FOREIGN KEY (coupon_id) REFERENCES coupons (id) ON DELETE CASCADE,
  CONSTRAINT fk_allowed_user   FOREIGN KEY (user_id)   REFERENCES users (id)   ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS transactions (
  id               INT            NOT NULL AUTO_INCREMENT,
  user_id          INT            NOT NULL,
  coupon_id        INT            NOT NULL,
  original_amount  DECIMAL(12,2)  NOT NULL,
  discount_amount  DECIMAL(12,2)  NOT NULL,
  final_amount     DECIMAL(12,2)  NOT NULL,
  status           VARCHAR(20)    NOT NULL DEFAULT 'SUCCESS',
  created_at       DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_transactions_user_coupon (user_id, coupon_id),
  KEY ix_transactions_coupon_id (coupon_id),
  CONSTRAINT ck_transactions_status CHECK (status IN ('PENDING','SUCCESS','FAILED')),
  CONSTRAINT fk_transactions_user   FOREIGN KEY (user_id)   REFERENCES users (id),
  CONSTRAINT fk_transactions_coupon FOREIGN KEY (coupon_id) REFERENCES coupons (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS coupon_redemptions (
  id              INT       NOT NULL AUTO_INCREMENT,
  user_id         INT       NOT NULL,
  coupon_id       INT       NOT NULL,
  transaction_id  INT       NOT NULL,
  redeemed_at     DATETIME  NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  -- THE concurrency guarantee: one redemption per (user, coupon), enforced by the database.
  UNIQUE KEY uq_redemption_user_coupon (user_id, coupon_id),
  UNIQUE KEY uq_redemption_transaction (transaction_id),
  KEY ix_redemptions_coupon_id (coupon_id),
  CONSTRAINT fk_redemption_user        FOREIGN KEY (user_id)        REFERENCES users (id),
  CONSTRAINT fk_redemption_coupon      FOREIGN KEY (coupon_id)      REFERENCES coupons (id),
  CONSTRAINT fk_redemption_transaction FOREIGN KEY (transaction_id) REFERENCES transactions (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
