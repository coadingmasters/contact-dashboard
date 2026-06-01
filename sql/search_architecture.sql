CREATE TABLE IF NOT EXISTS contact_search_index (
  contact_id BIGINT UNSIGNED NOT NULL PRIMARY KEY,
  full_name VARCHAR(191) NOT NULL,
  full_name_norm VARCHAR(191) NOT NULL,
  email VARCHAR(255) NOT NULL,
  email_domain VARCHAR(191) NOT NULL,
  job_title VARCHAR(191) NULL,
  job_title_norm VARCHAR(191) NULL,
  company_name VARCHAR(191) NULL,
  company_name_norm VARCHAR(191) NULL,
  industry VARCHAR(191) NULL,
  industry_norm VARCHAR(191) NULL,
  city VARCHAR(120) NULL,
  city_norm VARCHAR(120) NULL,
  region VARCHAR(120) NULL,
  region_norm VARCHAR(120) NULL,
  country VARCHAR(120) NULL,
  country_norm VARCHAR(120) NULL,
  source VARCHAR(120) NULL,
  source_norm VARCHAR(120) NULL,
  has_email TINYINT(1) NOT NULL,
  has_mobile TINYINT(1) NOT NULL,
  has_phone TINYINT(1) NOT NULL,
  verification_status VARCHAR(32) NULL,
  quality_score SMALLINT UNSIGNED NOT NULL,
  row_checksum BINARY(16) NOT NULL,
  updated_at DATETIME NOT NULL,
  search_text TEXT NOT NULL,
  FULLTEXT KEY ft_search_text (search_text),
  KEY idx_quality_cursor (quality_score DESC, contact_id DESC),
  KEY idx_country_title_cursor (country_norm, job_title_norm, quality_score DESC, contact_id DESC),
  KEY idx_city_title_cursor (city_norm, job_title_norm, quality_score DESC, contact_id DESC),
  KEY idx_company_cursor (company_name_norm, quality_score DESC, contact_id DESC),
  KEY idx_domain_cursor (email_domain, quality_score DESC, contact_id DESC),
  KEY idx_source_cursor (source_norm, quality_score DESC, contact_id DESC),
  KEY idx_updated_at (updated_at),
  KEY idx_country_norm (country_norm),
  KEY idx_city_norm (city_norm),
  KEY idx_job_title_norm (job_title_norm),
  KEY idx_company_name_norm (company_name_norm)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS suggest_titles (
  term_norm VARCHAR(191) NOT NULL PRIMARY KEY,
  display_value VARCHAR(191) NOT NULL,
  doc_count INT UNSIGNED NOT NULL,
  popularity_score INT UNSIGNED NOT NULL DEFAULT 0,
  updated_at DATETIME NOT NULL,
  KEY idx_rank (popularity_score DESC, doc_count DESC),
  KEY idx_updated_at (updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS suggest_companies LIKE suggest_titles;
CREATE TABLE IF NOT EXISTS suggest_cities LIKE suggest_titles;
CREATE TABLE IF NOT EXISTS suggest_sources LIKE suggest_titles;

CREATE TABLE IF NOT EXISTS search_facet_cache (
  cache_key CHAR(40) NOT NULL PRIMARY KEY,
  filters_json JSON NOT NULL,
  payload_json JSON NOT NULL,
  hit_count INT UNSIGNED NOT NULL DEFAULT 0,
  refreshed_at DATETIME NOT NULL,
  expires_at DATETIME NOT NULL,
  KEY idx_expires_at (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS search_trends_daily (
  bucket_date DATE NOT NULL,
  query_text VARCHAR(255) NOT NULL,
  total INT UNSIGNED NOT NULL,
  PRIMARY KEY (bucket_date, query_text),
  KEY idx_total (total)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS profile_views_daily (
  bucket_date DATE NOT NULL,
  emails_id BIGINT UNSIGNED NOT NULL,
  total INT UNSIGNED NOT NULL,
  PRIMARY KEY (bucket_date, emails_id),
  KEY idx_total (total)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
