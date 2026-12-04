-- LearnPark Referral & Analytics MySQL Schema (MySQL 8.0+)
CREATE DATABASE IF NOT EXISTS learnpark CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE learnpark;

-- 1. User referral identity & banked cross-session rewards
CREATE TABLE IF NOT EXISTS lp_referral_users (
  device_id        VARCHAR(64)  NOT NULL PRIMARY KEY,
  ref_code         VARCHAR(16)  NOT NULL UNIQUE,
  nickname         VARCHAR(32)  NOT NULL DEFAULT '小飞侠',
  total_referrals  INT UNSIGNED NOT NULL DEFAULT 0,
  revive_hearts    INT UNSIGNED NOT NULL DEFAULT 0,
  melon_upgrade    INT UNSIGNED NOT NULL DEFAULT 0,
  melon_shake      INT UNSIGNED NOT NULL DEFAULT 0,
  pending_new      INT UNSIGNED NOT NULL DEFAULT 0,
  created_at       TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at       TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_ref_code (ref_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2. Referral attribution log (1 invitee device can only be attributed once in lifetime)
CREATE TABLE IF NOT EXISTS lp_referral_events (
  id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  inviter_device   VARCHAR(64)     NOT NULL,
  invitee_device   VARCHAR(64)     NOT NULL UNIQUE,
  ref_code         VARCHAR(16)     NOT NULL,
  game_id          VARCHAR(32)     NOT NULL DEFAULT 'home',
  client_ip        VARCHAR(64)     NOT NULL DEFAULT '',
  rewarded         TINYINT(1)      NOT NULL DEFAULT 1,
  created_at       TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_inviter_date (inviter_device, created_at),
  INDEX idx_ip_date (client_ip, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3. Lightweight UV / PV / Foreground Dwell Analytics table
CREATE TABLE IF NOT EXISTS lp_analytics_events (
  id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  event_name       VARCHAR(32)     NOT NULL,
  device_id        VARCHAR(64)     NOT NULL,
  session_id       VARCHAR(64)     NOT NULL DEFAULT '',
  game_id          VARCHAR(32)     NOT NULL DEFAULT 'home',
  dwell_sec        INT UNSIGNED    NOT NULL DEFAULT 0,
  path             VARCHAR(255)    NOT NULL DEFAULT '/',
  referrer         VARCHAR(255)    NOT NULL DEFAULT '',
  client_ip        VARCHAR(64)     NOT NULL DEFAULT '',
  created_at       TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_event_date (event_name, created_at),
  INDEX idx_game_date (game_id, created_at),
  INDEX idx_device_date (device_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
